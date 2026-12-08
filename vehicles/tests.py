from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import UserProfile
from vehicare.factories import PASSWORD, make_user, make_vehicle
from vehicles.models import Vehicle

VALID = {'vehicle_type': 'CAR', 'brand': 'Nissan', 'model': 'Navara', 'year': '2021', 'plate_number': 'xyz 987'}


class VehicleTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user('owner1')
        cls.other = make_user('owner2')
        cls.admin = make_user('admin1', UserProfile.Role.ADMIN)
        cls.vehicle = make_vehicle(cls.owner)
        cls.other_vehicle = make_vehicle(cls.other, plate='OTH 1111')

    def login(self, user):
        self.client.login(username=user.username, password=PASSWORD)


class VehicleCreateTests(VehicleTestBase):
    def test_create_vehicle_valid(self):
        self.login(self.owner)
        response = self.client.post(reverse('vehicles:add'), VALID)
        vehicle = Vehicle.objects.get(brand='Nissan')
        self.assertRedirects(response, reverse('vehicles:detail', args=[vehicle.pk]))
        self.assertEqual(vehicle.user, self.owner)
        self.assertEqual(vehicle.plate_number, 'XYZ 987')  # saved in uppercase

    def test_create_vehicle_invalid_year_rejected(self):
        self.login(self.owner)
        for bad_year in ('1800', '2999', '-5', 'abc'):
            response = self.client.post(reverse('vehicles:add'), {**VALID, 'year': bad_year})
            self.assertEqual(response.status_code, 200, bad_year)
            self.assertIn('year', response.context['form'].errors, bad_year)
        self.assertFalse(Vehicle.objects.filter(brand='Nissan').exists())

    def test_create_vehicle_blank_fields_rejected(self):
        self.login(self.owner)
        response = self.client.post(reverse('vehicles:add'), {**VALID, 'brand': '   ', 'model': ''})
        form = response.context['form']
        self.assertIn('brand', form.errors)
        self.assertIn('model', form.errors)

    def test_plate_with_bad_characters_rejected(self):
        self.login(self.owner)
        for plate in ('A', '<script>', 'AB;DROP TABLE', 'A' * 16):
            response = self.client.post(reverse('vehicles:add'), {**VALID, 'plate_number': plate})
            self.assertIn('plate_number', response.context['form'].errors, plate)

    def test_duplicate_plate_same_owner_rejected_but_other_owner_allowed(self):
        self.login(self.owner)
        response = self.client.post(reverse('vehicles:add'), {**VALID, 'plate_number': 'abc  1234'})
        self.assertIn('plate_number', response.context['form'].errors)
        self.assertEqual(Vehicle.objects.filter(user=self.owner).count(), 1)
        self.login(self.other)
        response = self.client.post(reverse('vehicles:add'), {**VALID, 'plate_number': 'ABC 1234'})
        self.assertEqual(response.status_code, 302)

    def test_database_constraint_blocks_duplicate_plate(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_vehicle(self.owner, plate='ABC 1234')

    def test_owner_field_cannot_be_forged(self):
        self.login(self.owner)
        self.client.post(reverse('vehicles:add'), {**VALID, 'user': self.other.pk})
        self.assertEqual(Vehicle.objects.get(brand='Nissan').user, self.owner)

    def test_double_submit_does_not_create_two_vehicles(self):
        self.login(self.owner)
        self.client.post(reverse('vehicles:add'), VALID)
        response = self.client.post(reverse('vehicles:add'), VALID)  # same plate again
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Vehicle.objects.filter(brand='Nissan').count(), 1)


class VehicleAccessTests(VehicleTestBase):
    def test_all_vehicle_pages_require_login(self):
        pk = self.vehicle.pk
        urls = [
            reverse('vehicles:list'), reverse('vehicles:add'), reverse('vehicles:admin_list'),
            reverse('vehicles:detail', args=[pk]), reverse('vehicles:edit', args=[pk]),
            reverse('vehicles:delete', args=[pk]),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response['Location'].startswith(reverse('accounts:login')), url)

    def test_cannot_view_edit_or_delete_another_owners_vehicle(self):
        self.login(self.owner)
        pk = self.other_vehicle.pk
        for name in ('detail', 'edit', 'delete'):
            self.assertEqual(self.client.get(reverse(f'vehicles:{name}', args=[pk])).status_code, 404, name)
        self.assertEqual(
            self.client.post(reverse('vehicles:edit', args=[pk]), {**VALID, 'brand': 'Hacked'}).status_code, 404
        )
        self.assertEqual(self.client.post(reverse('vehicles:delete', args=[pk])).status_code, 404)
        self.other_vehicle.refresh_from_db()
        self.assertNotEqual(self.other_vehicle.brand, 'Hacked')

    def test_other_owner_vehicle_not_in_list(self):
        self.login(self.owner)
        response = self.client.get(reverse('vehicles:list'))
        self.assertContains(response, 'ABC 1234')
        self.assertNotContains(response, 'OTH 1111')

    def test_owner_cannot_open_admin_overview_and_admin_cannot_use_owner_pages(self):
        self.login(self.owner)
        self.assertRedirects(
            self.client.get(reverse('vehicles:admin_list')), reverse('dashboard:home'), fetch_redirect_response=False
        )
        self.client.logout()
        self.login(self.admin)
        for name in ('list', 'add'):
            self.assertEqual(self.client.get(reverse(f'vehicles:{name}')).status_code, 302, name)
        self.assertEqual(self.client.post(reverse('vehicles:delete', args=[self.vehicle.pk])).status_code, 302)
        self.assertTrue(Vehicle.objects.filter(pk=self.vehicle.pk).exists())
        self.assertContains(self.client.get(reverse('vehicles:admin_list')), 'OTH 1111')

    def test_csrf_token_is_required_on_post(self):
        strict = Client(enforce_csrf_checks=True)
        strict.login(username='owner1', password=PASSWORD)
        response = strict.post(reverse('vehicles:add'), VALID)
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, '403.html')
        self.assertFalse(Vehicle.objects.filter(brand='Nissan').exists())


class VehicleDeleteAndEditTests(VehicleTestBase):
    def test_delete_needs_confirmation_and_only_post_deletes(self):
        self.login(self.owner)
        url = reverse('vehicles:delete', args=[self.vehicle.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'vehicles/confirm_delete.html')
        self.assertTrue(Vehicle.objects.filter(pk=self.vehicle.pk).exists())
        response = self.client.post(url)
        self.assertRedirects(response, reverse('vehicles:list'))
        self.assertFalse(Vehicle.objects.filter(pk=self.vehicle.pk).exists())

    def test_edit_valid_and_duplicate_plate_blocked(self):
        second = make_vehicle(self.owner, plate='SEC 2222', brand='Honda', model='Click')
        self.login(self.owner)
        ok = self.client.post(reverse('vehicles:edit', args=[second.pk]), {**VALID, 'plate_number': 'SEC 2222'})
        self.assertEqual(ok.status_code, 302)
        second.refresh_from_db()
        self.assertEqual(second.brand, 'Nissan')
        dup = self.client.post(reverse('vehicles:edit', args=[second.pk]), {**VALID, 'plate_number': 'ABC 1234'})
        self.assertIn('plate_number', dup.context['form'].errors)


class VehicleListTests(VehicleTestBase):
    def test_search_filter_and_hostile_parameters(self):
        make_vehicle(self.owner, plate='MOTO 55', brand='Yamaha', model='NMAX', vtype='MOTORCYCLE')
        self.login(self.owner)
        url = reverse('vehicles:list')
        self.assertContains(self.client.get(url, {'q': 'yamaha'}), 'NMAX')
        self.assertNotContains(self.client.get(url, {'type': 'MOTORCYCLE'}), 'Vios')
        for params in ({'page': 'abc'}, {'page': '99999999999'}, {'type': '<script>'}, {'q': "' OR 1=1 --"}):
            self.assertEqual(self.client.get(url, params).status_code, 200, params)

    def test_list_is_paginated(self):
        for i in range(12):
            make_vehicle(self.owner, plate=f'PG {i:03d}', brand=f'Brand{i:02d}')
        self.login(self.owner)
        page1 = self.client.get(reverse('vehicles:list'))
        self.assertEqual(len(page1.context['vehicles']), 10)
        page2 = self.client.get(reverse('vehicles:list'), {'page': 2})
        self.assertEqual(len(page2.context['vehicles']), 3)

    def test_unknown_vehicle_id_shows_custom_404(self):
        self.login(self.owner)
        response = self.client.get(reverse('vehicles:detail', args=[999999]))
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')
        self.assertEqual(self.client.get('/vehicles/not-a-number/').status_code, 404)
