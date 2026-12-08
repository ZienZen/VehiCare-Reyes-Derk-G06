from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from maintenance.models import MaintenanceRecord, MaintenanceType, Reminder
from vehicare.factories import PASSWORD, make_user, make_vehicle
from vehicles.models import Vehicle


class MaintenanceTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user('owner1')
        cls.other = make_user('owner2')
        cls.admin = make_user('admin1', UserProfile.Role.ADMIN)
        cls.vehicle = make_vehicle(cls.owner, year=2018)
        cls.other_vehicle = make_vehicle(cls.other, plate='OTH 1111', year=2018)
        cls.mtype = MaintenanceType.objects.get_or_create(type_name='Oil Change')[0]
        cls.today = timezone.localdate()

    def login(self, user):
        self.client.login(username=user.username, password=PASSWORD)

    def payload(self, **overrides):
        data = {
            'vehicle': self.vehicle.pk, 'maintenance_type': self.mtype.pk,
            'service_date': (self.today - timedelta(days=5)).isoformat(),
            'odometer_km': '45000', 'cost': '1800.50', 'remind_after_months': '6', 'notes': 'Synthetic oil',
        }
        data.update(overrides)
        return data

    def make_record(self, vehicle=None, months=None, days_ago=10, mtype=None):
        record = MaintenanceRecord.objects.create(
            vehicle=vehicle or self.vehicle, maintenance_type=mtype or self.mtype,
            service_date=self.today - timedelta(days=days_ago), odometer_km=1000, remind_after_months=months,
        )
        return record


class MaintenanceCreateTests(MaintenanceTestBase):
    def test_create_record_valid_also_creates_reminder(self):
        self.login(self.owner)
        response = self.client.post(reverse('maintenance:add'), self.payload())
        record = MaintenanceRecord.objects.get()
        self.assertRedirects(response, reverse('maintenance:detail', args=[record.pk]))
        self.assertEqual(record.cost, Decimal('1800.50'))
        reminder = Reminder.objects.get(source_record=record)
        self.assertEqual(reminder.status, Reminder.Status.PENDING)
        self.assertEqual(reminder.vehicle, self.vehicle)

    def test_future_service_date_rejected(self):
        self.login(self.owner)
        future = (self.today + timedelta(days=3)).isoformat()
        response = self.client.post(reverse('maintenance:add'), self.payload(service_date=future))
        self.assertIn('service_date', response.context['form'].errors)
        self.assertEqual(MaintenanceRecord.objects.count(), 0)

    def test_negative_and_oversized_numbers_rejected_without_crashing(self):
        self.login(self.owner)
        bad_values = [
            {'odometer_km': '-1'}, {'odometer_km': '99999999999999'}, {'odometer_km': 'abc'},
            {'cost': '-5'}, {'cost': '12345678901'}, {'cost': 'free'},
        ]
        for extra in bad_values:
            response = self.client.post(reverse('maintenance:add'), self.payload(**extra))
            self.assertEqual(response.status_code, 200, extra)
            self.assertTrue(response.context['form'].errors, extra)
        self.assertEqual(MaintenanceRecord.objects.count(), 0)

    def test_cannot_log_maintenance_for_another_owners_vehicle(self):
        self.login(self.owner)
        response = self.client.post(reverse('maintenance:add'), self.payload(vehicle=self.other_vehicle.pk))
        self.assertIn('vehicle', response.context['form'].errors)
        self.assertEqual(MaintenanceRecord.objects.count(), 0)

    def test_service_before_vehicle_model_year_rejected(self):
        self.login(self.owner)
        response = self.client.post(reverse('maintenance:add'), self.payload(service_date='2010-01-01'))
        self.assertIn('service_date', response.context['form'].errors)

    def test_reminder_interval_already_in_the_past_rejected(self):
        self.login(self.owner)
        old = (self.today - timedelta(days=400)).isoformat()
        response = self.client.post(reverse('maintenance:add'), self.payload(service_date=old, remind_after_months='1'))
        self.assertIn('remind_after_months', response.context['form'].errors)

    def test_second_service_replaces_older_pending_reminder(self):
        self.login(self.owner)
        self.client.post(reverse('maintenance:add'), self.payload(service_date=(self.today - timedelta(days=60)).isoformat()))
        self.client.post(reverse('maintenance:add'), self.payload(service_date=(self.today - timedelta(days=1)).isoformat()))
        self.assertEqual(Reminder.objects.filter(status=Reminder.Status.PENDING).count(), 1)
        self.assertEqual(Reminder.objects.filter(status=Reminder.Status.DONE).count(), 1)

    def test_edit_updates_reminder_and_removing_interval_removes_it(self):
        record = self.make_record(months=6)
        from maintenance.models import sync_reminder
        sync_reminder(record)
        self.login(self.owner)
        response = self.client.post(
            reverse('maintenance:edit', args=[record.pk]), self.payload(remind_after_months='', service_date=record.service_date.isoformat())
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Reminder.objects.filter(source_record=record).exists())


class MaintenanceAccessTests(MaintenanceTestBase):
    def test_all_maintenance_pages_require_login(self):
        record = self.make_record(months=3)
        urls = [
            reverse('maintenance:list'), reverse('maintenance:add'), reverse('maintenance:reminders'),
            reverse('maintenance:admin_list'), reverse('maintenance:detail', args=[record.pk]),
            reverse('maintenance:edit', args=[record.pk]), reverse('maintenance:delete', args=[record.pk]),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response['Location'].startswith(reverse('accounts:login')), url)

    def test_cannot_touch_another_owners_record_or_reminder(self):
        from maintenance.models import sync_reminder
        record = self.make_record(vehicle=self.other_vehicle, months=3)
        reminder = sync_reminder(record)
        self.login(self.owner)
        for name in ('detail', 'edit', 'delete'):
            self.assertEqual(self.client.get(reverse(f'maintenance:{name}', args=[record.pk])).status_code, 404, name)
        self.assertEqual(self.client.post(reverse('maintenance:delete', args=[record.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('maintenance:reminder_done', args=[reminder.pk])).status_code, 404)
        self.assertTrue(MaintenanceRecord.objects.filter(pk=record.pk).exists())
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, Reminder.Status.PENDING)

    def test_mark_done_is_post_only(self):
        from maintenance.models import sync_reminder
        reminder = sync_reminder(self.make_record(months=3))
        self.login(self.owner)
        url = reverse('maintenance:reminder_done', args=[reminder.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, Reminder.Status.PENDING)
        self.assertEqual(self.client.post(url).status_code, 302)
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, Reminder.Status.DONE)

    def test_mark_done_ignores_external_redirect_target(self):
        from maintenance.models import sync_reminder
        reminder = sync_reminder(self.make_record(months=3))
        self.login(self.owner)
        response = self.client.post(reverse('maintenance:reminder_done', args=[reminder.pk]), {'next': 'https://evil.example/'})
        self.assertRedirects(response, reverse('maintenance:reminders'))

    def test_admin_is_read_only_and_owner_cannot_open_admin_list(self):
        self.make_record(months=3)
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse('maintenance:admin_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('maintenance:add')).status_code, 302)
        self.client.logout()
        self.login(self.owner)
        self.assertEqual(self.client.get(reverse('maintenance:admin_list')).status_code, 302)

    def test_delete_needs_post_and_removes_reminder_too(self):
        from maintenance.models import sync_reminder
        record = self.make_record(months=3)
        sync_reminder(record)
        self.login(self.owner)
        url = reverse('maintenance:delete', args=[record.pk])
        self.assertTemplateUsed(self.client.get(url), 'maintenance/confirm_delete.html')
        self.assertTrue(MaintenanceRecord.objects.filter(pk=record.pk).exists())
        self.client.post(url)
        self.assertFalse(MaintenanceRecord.objects.filter(pk=record.pk).exists())
        self.assertEqual(Reminder.objects.count(), 0)


class MaintenancePagesTests(MaintenanceTestBase):
    def test_all_maintenance_screens_render(self):
        """Regression for PD2 ISS-01 (TemplateDoesNotExist on /maintenance/)."""
        from maintenance.models import sync_reminder
        record = self.make_record(months=3)
        sync_reminder(record)
        self.login(self.owner)
        for url in (
            reverse('maintenance:list'), reverse('maintenance:add'), reverse('maintenance:reminders'),
            reverse('maintenance:detail', args=[record.pk]), reverse('maintenance:edit', args=[record.pk]),
            reverse('maintenance:delete', args=[record.pk]), reverse('dashboard:owner'),
        ):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_filter_parameters_cannot_crash_the_page(self):
        self.make_record()
        self.login(self.owner)
        for params in ({'vehicle': '²'}, {'vehicle': '9' * 40}, {'type': 'abc'}, {'vehicle': '-1'}, {'page': 'x'}):
            self.assertEqual(self.client.get(reverse('maintenance:list'), params).status_code, 200, params)
            self.assertEqual(self.client.get(reverse('maintenance:add'), params).status_code, 200, params)

    def test_deleting_vehicle_removes_its_records_and_reminders(self):
        from maintenance.models import sync_reminder
        sync_reminder(self.make_record(months=3))
        self.login(self.owner)
        self.client.post(reverse('vehicles:delete', args=[self.vehicle.pk]))
        self.assertFalse(Vehicle.objects.filter(pk=self.vehicle.pk).exists())
        self.assertEqual(MaintenanceRecord.objects.count(), 0)
        self.assertEqual(Reminder.objects.count(), 0)

    def test_record_list_is_paginated(self):
        for i in range(12):
            self.make_record(days_ago=i + 1)
        self.login(self.owner)
        self.assertEqual(len(self.client.get(reverse('maintenance:list')).context['records']), 10)
        self.assertEqual(len(self.client.get(reverse('maintenance:list'), {'page': 2}).context['records']), 2)
