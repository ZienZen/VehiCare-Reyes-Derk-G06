from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MB
ALLOWED_PHOTO_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.webp')

contact_number_validator = RegexValidator(
    regex=r'^[0-9+()\- ]{7,20}$',
    message='Enter a valid contact number (7 to 20 digits, spaces, +, - or parentheses).',
)


def validate_photo(upload):
    """Limit profile photos by size and file type (Pillow already checks it is a real image)."""
    if upload.size > MAX_PHOTO_BYTES:
        raise ValidationError('The photo is too large. Please upload an image of 2 MB or less.')
    name = (upload.name or '').lower()
    if not name.endswith(ALLOWED_PHOTO_EXTENSIONS):
        raise ValidationError('Upload a JPG, PNG, or WebP image.')
