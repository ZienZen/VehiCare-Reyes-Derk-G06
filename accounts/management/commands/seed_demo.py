"""Create demo accounts (one per role) and sample vehicles and maintenance records.

Safe to run more than once: existing rows are kept. Run with:  python manage.py seed_demo
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import UserProfile
from maintenance.models import MaintenanceRecord, MaintenanceType, sync_reminder
from vehicles.models import Vehicle

User = get_user_model()
DEMO_PASSWORD = 'VehiCare-Demo-2026'

VEHICLES = [
    ('CAR', 'Toyota', 'Vios', 2019, 'DEMO 101'),
    ('MOTORCYCLE', 'Honda', 'Click 125', 2021, 'DEMO 202'),
    ('CAR', 'Mitsubishi', 'Mirage', 2017, 'DEMO 303'),
]
# (vehicle plate, service type, days ago, odometer km, cost, remind after months)
RECORDS = [
    ('DEMO 101', 'Oil Change', 20, 48200, '1850.00', 6),
    ('DEMO 101', 'Tire Rotation', 120, 45100, '600.00', 12),
    ('DEMO 202', 'Oil Change', 160, 9800, '450.00', 6),
    ('DEMO 303', 'Brake Pads', 60, 120500, '3200.00', 3),
]


class Command(BaseCommand):
    help = 'Create demo accounts and sample data for the VehiCare demonstration.'

    @transaction.atomic
    def handle(self, *args, **options):
        admin = self._user('demo_admin', 'Demo Admin', UserProfile.Role.ADMIN)
        owner = self._user('demo_owner', 'Demo Owner', UserProfile.Role.VEHICLE_OWNER)
        today = timezone.localdate()
        by_plate = {}
        for vtype, brand, model, year, plate in VEHICLES:
            by_plate[plate], _ = Vehicle.objects.get_or_create(
                user=owner, plate_number=plate,
                defaults={'vehicle_type': vtype, 'brand': brand, 'model': model, 'year': year},
            )
        for plate, type_name, days, km, cost, months in RECORDS:
            mtype, _ = MaintenanceType.objects.get_or_create(type_name=type_name)
            record, created = MaintenanceRecord.objects.get_or_create(
                vehicle=by_plate[plate], maintenance_type=mtype,
                service_date=today - timedelta(days=days),
                defaults={'odometer_km': km, 'cost': cost, 'remind_after_months': months, 'notes': 'Demo data'},
            )
            if created:
                sync_reminder(record)
        self.stdout.write(self.style.SUCCESS(
            f'Demo data ready. Accounts: {admin.username} (Admin), {owner.username} (Vehicle Owner). '
            f'Password for both: {DEMO_PASSWORD}'
        ))

    def _user(self, username, full_name, role):
        user, created = User.objects.get_or_create(username=username, defaults={'email': f'{username}@example.com'})
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        profile = user.profile
        profile.full_name, profile.role = full_name, role
        profile.save()
        return user
