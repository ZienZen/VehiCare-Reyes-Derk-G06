"""Small helpers shared by several apps."""
from django.core.paginator import Paginator

PER_PAGE = 10


def paginate(request, queryset, per_page=PER_PAGE):
    """Return (page, query_string). A bad or out-of-range ?page= falls back to a valid page.

    query_string is the current GET data without "page", so pager links keep the filters.
    """
    page = Paginator(queryset, per_page).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return page, params.urlencode()


def positive_int(value, max_digits=9):
    """Turn a query-string value into a safe int, or None.

    Only plain ASCII digits are accepted, and the length is capped so a hostile value
    (for example '²' or 40 nines) can never reach the database and cause a 500 error.
    """
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= max_digits:
        return int(value)
    return None
