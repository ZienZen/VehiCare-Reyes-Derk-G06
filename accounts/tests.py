import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import UserProfile
from accounts.validators import MAX_PHOTO_BYTES
from vehicare.factories import PASSWORD, make_user

REGISTER = {
    'full_name': 'New Person', 'username': 'newperson', 'email': 'new@example.com',
    'password1': PASSWORD, 'password2': PASSWORD,
}


def png_bytes():
    buffer = BytesIO()
    Image.new('RGB', (4, 4), 'gold').save(buffer, 'PNG')
    return buffer.getvalue()


class StandardFeatureTests(TestCase):
    """The PD1 features must still work after hardening."""

    def test_registration_valid_creates_owner_with_hashed_password(self):
        response = self.client.post(reverse('accounts:register'), REGISTER)
        self.assertRedirects(response, reverse('accounts:login'))
        user = UserProfile.objects.get(user__username='newperson')
        self.assertEqual(user.role, UserProfile.Role.VEHICLE_OWNER)
        self.assertNotEqual(user.user.password, PASSWORD)

    def test_registration_rejects_mismatch_duplicate_email_and_weak_password(self):
        make_user('taken')
        for change in ({'password2': 'different'}, {'email': 'taken@example.com'}, {'password1': '123', 'password2': '123'}):
            response = self.client.post(reverse('accounts:register'), {**REGISTER, **change})
            self.assertEqual(response.status_code, 200, change)
            self.assertTrue(response.context['form'].errors, change)
        self.assertFalse(UserProfile.objects.filter(user__username='newperson').exists())

    def test_login_logout_and_protected_pages(self):
        make_user('person')
        self.assertEqual(self.client.get(reverse('dashboard:owner')).status_code, 302)
        bad = self.client.post(reverse('accounts:login'), {'username': 'person', 'password': 'wrong'})
        self.assertContains(bad, 'Invalid username or password')
        self.client.post(reverse('accounts:login'), {'username': 'person', 'password': PASSWORD})
        self.assertEqual(self.client.get(reverse('dashboard:owner')).status_code, 200)
        self.assertEqual(self.client.get(reverse('accounts:logout')).status_code, 405)  # logout is POST only
        self.client.post(reverse('accounts:logout'))
        self.assertEqual(self.client.get(reverse('dashboard:owner')).status_code, 302)

    def test_role_based_dashboards(self):
        make_user('owner1')
        make_user('admin1', UserProfile.Role.ADMIN)
        self.client.login(username='owner1', password=PASSWORD)
        self.assertRedirects(self.client.get(reverse('dashboard:home')), reverse('dashboard:owner'), fetch_redirect_response=False)
        self.assertRedirects(self.client.get(reverse('dashboard:admin')), reverse('dashboard:home'), fetch_redirect_response=False)
        self.client.logout()
        self.client.login(username='admin1', password=PASSWORD)
        self.assertRedirects(self.client.get(reverse('dashboard:home')), reverse('dashboard:admin'), fetch_redirect_response=False)
        self.assertRedirects(self.client.get(reverse('dashboard:owner')), reverse('dashboard:home'), fetch_redirect_response=False)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user('person')
        self.client.login(username='person', password=PASSWORD)
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)

    def post(self, **extra):
        data = {'full_name': 'Person One', 'email': 'person@example.com', 'contact_number': '0917 123 4567'}
        data.update(extra)
        return self.client.post(reverse('accounts:profile'), data)

    def test_profile_update_cannot_change_role(self):
        response = self.post(role='ADMIN')
        self.assertRedirects(response, reverse('accounts:profile'))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.role, UserProfile.Role.VEHICLE_OWNER)

    def test_profile_rejects_email_used_by_another_account_and_bad_phone(self):
        make_user('someone')
        self.assertIn('email', self.post(email='someone@example.com').context['form'].errors)
        self.assertIn('contact_number', self.post(contact_number='call me maybe').context['form'].errors)

    def test_profile_photo_size_and_type_validated(self):
        with override_settings(MEDIA_ROOT=self.media):
            big = SimpleUploadedFile('big.png', b'x' * (MAX_PHOTO_BYTES + 1), content_type='image/png')
            response = self.client.post(reverse('accounts:profile'), {
                'full_name': 'P', 'email': 'person@example.com', 'profile_photo': big})
            self.assertIn('profile_photo', response.context['form'].errors)
            fake = SimpleUploadedFile('notes.txt', b'not an image', content_type='text/plain')
            response = self.client.post(reverse('accounts:profile'), {
                'full_name': 'P', 'email': 'person@example.com', 'profile_photo': fake})
            self.assertIn('profile_photo', response.context['form'].errors)
            good = SimpleUploadedFile('ok.png', png_bytes(), content_type='image/png')
            response = self.client.post(reverse('accounts:profile'), {
                'full_name': 'P', 'email': 'person@example.com', 'profile_photo': good})
            self.assertRedirects(response, reverse('accounts:profile'))


class ErrorPageTests(TestCase):
    def test_unknown_url_shows_custom_404_not_debug_page(self):
        response = self.client.get('/no/such/page/')
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')
        self.assertNotContains(response, 'Traceback', status_code=404)

    def test_500_page_renders_without_any_context(self):
        html = render_to_string('500.html')
        self.assertIn('Something went wrong', html)


class SeedDemoTests(TestCase):
    def test_seed_demo_creates_one_account_per_role_and_is_repeatable(self):
        from django.core.management import call_command

        from maintenance.models import MaintenanceRecord, Reminder
        from vehicles.models import Vehicle

        call_command('seed_demo', verbosity=0)
        call_command('seed_demo', verbosity=0)  # running twice must not duplicate anything
        self.assertEqual(UserProfile.objects.get(user__username='demo_admin').role, UserProfile.Role.ADMIN)
        self.assertEqual(UserProfile.objects.get(user__username='demo_owner').role, UserProfile.Role.VEHICLE_OWNER)
        self.assertEqual(Vehicle.objects.count(), 3)
        self.assertEqual(MaintenanceRecord.objects.count(), 4)
        self.assertGreaterEqual(Reminder.objects.count(), 1)
        self.assertTrue(self.client.login(username='demo_owner', password='VehiCare-Demo-2026'))
