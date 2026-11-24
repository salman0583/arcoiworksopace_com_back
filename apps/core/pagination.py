from rest_framework.pagination import PageNumberPagination


class StandardResultsSetPagination(PageNumberPagination):
    """
    Standard pagination for ARCO IT HUB.
    Defaults to 10 items per page and allows clients to customize via ?page_size=N.
    """
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100
