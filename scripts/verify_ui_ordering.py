import os
import sys
import django

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'arco_hub.settings')
django.setup()

from apps.assets.models import Asset, AssetType
from rest_framework.test import APIClient
from apps.accounts.models import User

user = User.objects.filter(role='super_admin').first() or User.objects.first()
client = APIClient()
client.force_authenticate(user=user)

# 1. Test /api/v1/assets/ default page 1
res = client.get('/api/v1/assets/?page=1&page_size=10')
assert res.status_code == 200, f'Status {res.status_code}'
data = res.json()
print(f'Total count: {data["count"]}')
print('Page 1 Asset Tags:', [item['asset_tag'] for item in data['results']])

# 2. Test /api/v1/assets/ page 3 (transition to Monitor)
res3 = client.get('/api/v1/assets/?page=3&page_size=10')
data3 = res3.json()
print('Page 3 Asset Tags (Laptop -> Monitor transition):', [item['asset_tag'] for item in data3['results']])

# 3. Test /api/v1/assets/ last page (18) (HDMI cables)
res_last = client.get('/api/v1/assets/?page=18&page_size=10')
assert res_last.status_code == 200
data_last = res_last.json()
print('Last Page (18) Asset Tags (HDMI):', [item['asset_tag'] for item in data_last['results']])

# 4. Test /api/v1/assets/types/
res_types = client.get('/api/v1/assets/types/')
assert res_types.status_code == 200
types_data = res_types.json()
print('Asset Types Order:', [t['name'] for t in types_data])
print('ALL VERIFICATION CHECKS PASSED!')
