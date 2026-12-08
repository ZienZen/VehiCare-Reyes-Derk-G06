"""Helpers that build test data. Used only by the automated tests."""
from django.contrib.auth import get_user_model

from accounts.models import UserProfile
from vehicles.models import Vehicle

PASSWORD = 'S3cure-Test-Pass!'
User = get_user_model()


def make_user(username, role=UserProfile.Role.VEHICLE_OWNER):
    user = User.objects.create_user(username=username, email=f'{username}@example.com', password=PASSWORD)
    profile = user.profile  # created by the post_save signal
    profile.role = role
    profile.full_name = username.title()
    profile.save()
    return user


def make_vehicle(user, plate='ABC 1234', brand='Toyota', model='Vios', year=2020, vtype=Vehicle.VehicleType.CAR):
    return Vehicle.objects.create(
        user=user, vehicle_type=vtype, brand=brand, model=model, year=year, plate_number=plate
    )
