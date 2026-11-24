import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'arco_hub.settings')

import django
django.setup()

from rest_framework.test import APIRequestFactory, force_authenticate
from apps.accounts.models import User
from apps.vendors.views import VendorListView, VendorStatsView, ContractListView

def test_apis():
    factory = APIRequestFactory()
    user = User.objects.get(email='syedsalman0583@gmail.com')

    # Test Vendor list API
    req = factory.get('/api/v1/vendors/')
    force_authenticate(req, user=user)
    view = VendorListView.as_view()
    res = view(req)
    print(f"GET /api/v1/vendors/ -> Status {res.status_code}, count: {res.data.get('count')}")
    assert res.status_code == 200
    assert res.data.get('count') == 0

    # Test Vendor stats API
    req = factory.get('/api/v1/vendors/stats/')
    force_authenticate(req, user=user)
    view = VendorStatsView.as_view()
    res = view(req)
    print(f"GET /api/v1/vendors/stats/ -> Status {res.status_code}, data: {res.data}")
    assert res.status_code == 200
    assert res.data.get('total_vendors') == 0
    assert res.data.get('active_vendors') == 0
    assert res.data.get('active_contracts') == 0

    # Test Contract list API
    req = factory.get('/api/v1/vendors/contracts/')
    force_authenticate(req, user=user)
    view = ContractListView.as_view()
    res = view(req)
    print(f"GET /api/v1/vendors/contracts/ -> Status {res.status_code}, count: {res.data.get('count')}")
    assert res.status_code == 200
    assert res.data.get('count') == 0

    print("\nAll Vendor API checks PASSED!")

if __name__ == '__main__':
    test_apis()
