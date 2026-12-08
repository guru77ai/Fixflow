"""
Tests for organization-scoped CRM catalogs (CustomerType, DeviceBrand, DeviceModel).
"""
from django.urls import reverse
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.forms import CustomerTypeForm, DeviceModelForm
from apps.crm.models import Customer, CustomerType, Device, DeviceBrand, DeviceModel


class CatalogHTMLViewTestCase(TenantTestCaseMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.type_a = CustomerType.objects.create(
            organization=self.organization, name='Retail', code='RTL'
        )
        self.type_b = CustomerType.objects.create(
            organization=self.other_organization, name='Retail', code='RTL'
        )
        self.brand_a = DeviceBrand.objects.create(
            organization=self.organization, name='Apple', code='APP'
        )
        self.brand_b = DeviceBrand.objects.create(
            organization=self.other_organization, name='Apple', code='APP'
        )
        self.model_a = DeviceModel.objects.create(
            organization=self.organization,
            name='iPhone 15', code='IP15', brand=self.brand_a
        )
        self.model_b = DeviceModel.objects.create(
            organization=self.other_organization,
            name='iPhone 15', code='IP15', brand=self.brand_b
        )

    def test_customer_type_list_is_org_scoped(self):
        response = self.client.get(reverse('crm:customertype_list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['types']), [self.type_a])

    def test_device_brand_list_is_org_scoped(self):
        response = self.client.get(reverse('crm:devicebrand_list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['brands']), [self.brand_a])

    def test_device_model_list_is_org_scoped(self):
        response = self.client.get(reverse('crm:devicemodel_list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['models']), [self.model_a])

    def test_create_customer_type_assigns_current_organization(self):
        response = self.client.post(reverse('crm:customertype_create'), {
            'name': 'Corporate',
            'code': 'CORP',
            'description': 'Corporate customers',
            'is_active': 'on',
        })
        self.assertEqual(response.status_code, 302)
        created = CustomerType.objects.get(code='CORP')
        self.assertEqual(created.organization, self.organization)

    def test_create_device_brand_assigns_current_organization(self):
        response = self.client.post(reverse('crm:devicebrand_create'), {
            'name': 'Samsung',
            'code': 'SAM',
            'website': 'https://www.samsung.com',
            'is_active': 'on',
        })
        self.assertEqual(response.status_code, 302)
        created = DeviceBrand.objects.get(code='SAM')
        self.assertEqual(created.organization, self.organization)

    def test_create_device_model_assigns_current_organization(self):
        response = self.client.post(reverse('crm:devicemodel_create'), {
            'brand': str(self.brand_a.pk),
            'name': 'Galaxy S23',
            'code': 'GS23',
            'is_active': 'on',
        })
        self.assertEqual(response.status_code, 302)
        created = DeviceModel.objects.get(code='GS23')
        self.assertEqual(created.organization, self.organization)
        self.assertEqual(created.brand, self.brand_a)

    def test_cannot_edit_other_org_customer_type(self):
        response = self.client.get(
            reverse('crm:customertype_edit', kwargs={'pk': self.type_b.pk})
        )
        self.assertEqual(response.status_code, 404)

    def test_cannot_delete_other_org_device_brand(self):
        response = self.client.post(
            reverse('crm:devicebrand_delete', kwargs={'pk': self.brand_b.pk})
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(DeviceBrand.objects.filter(pk=self.brand_b.pk).exists())

    def test_cannot_view_other_org_device_model(self):
        response = self.client.get(
            reverse('crm:devicemodel_detail', kwargs={'pk': self.model_b.pk})
        )
        self.assertEqual(response.status_code, 404)

    def test_duplicate_name_in_same_org_rejected(self):
        form = CustomerTypeForm(
            data={'name': 'Retail', 'code': 'RTL2', 'is_active': 'on'},
            organization=self.organization
        )
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_duplicate_code_in_same_org_rejected(self):
        form = CustomerTypeForm(
            data={'name': 'Other', 'code': 'RTL', 'is_active': 'on'},
            organization=self.organization
        )
        self.assertFalse(form.is_valid())
        self.assertIn('code', form.errors)

    def test_update_own_customer_type_with_same_values_valid(self):
        form = CustomerTypeForm(
            data={'name': 'Retail', 'code': 'RTL', 'is_active': 'on'},
            instance=self.type_a,
            organization=self.organization
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_same_name_in_other_org_allowed(self):
        form = CustomerTypeForm(
            data={'name': 'Corporate', 'code': 'CORP2', 'is_active': 'on'},
            organization=self.other_organization
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_device_model_form_rejects_foreign_brand(self):
        form = DeviceModelForm(
            data={
                'brand': str(self.brand_b.pk),
                'name': 'Galaxy S23',
                'code': 'GS23',
                'is_active': 'on',
            },
            organization=self.organization
        )
        self.assertFalse(form.is_valid())
        self.assertIn('brand', form.errors)

    def test_device_model_form_brand_queryset_is_org_scoped(self):
        form = DeviceModelForm(organization=self.organization)
        self.assertEqual(
            set(form.fields['brand'].queryset), {self.brand_a}
        )


class CatalogAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))
        self.type_b = CustomerType.objects.create(
            organization=self.other_organization, name='Retail', code='RTL'
        )
        self.brand_b = DeviceBrand.objects.create(
            organization=self.other_organization, name='Apple', code='APP'
        )
        self.model_b = DeviceModel.objects.create(
            organization=self.other_organization,
            name='iPhone 15', code='IP15', brand=self.brand_b
        )
        self.type_a = CustomerType.objects.create(
            organization=self.organization, name='Corporate', code='CORP'
        )
        self.brand_a = DeviceBrand.objects.create(
            organization=self.organization, name='Samsung', code='SAM'
        )

    def test_customer_type_list_is_org_scoped(self):
        response = self.client.get(reverse('customertype-list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [item['id'] for item in results]
        self.assertIn(str(self.type_a.pk), ids)
        self.assertNotIn(str(self.type_b.pk), ids)

    def test_customer_type_detail_of_other_org_is_404(self):
        response = self.client.get(
            reverse('customertype-detail', kwargs={'pk': self.type_b.pk})
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_device_brand_list_is_org_scoped(self):
        response = self.client.get(reverse('devicebrand-list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [item['id'] for item in results]
        self.assertIn(str(self.brand_a.pk), ids)
        self.assertNotIn(str(self.brand_b.pk), ids)

    def test_device_brand_detail_of_other_org_is_404(self):
        response = self.client.get(
            reverse('devicebrand-detail', kwargs={'pk': self.brand_b.pk})
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_device_model_list_is_org_scoped(self):
        response = self.client.get(reverse('devicemodel-list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [item['id'] for item in results]
        self.assertNotIn(str(self.model_b.pk), ids)

    def test_device_model_detail_of_other_org_is_404(self):
        response = self.client.get(
            reverse('devicemodel-detail', kwargs={'pk': self.model_b.pk})
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_device_create_with_foreign_brand_rejected(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='Jane',
            last_name='Smith',
        )
        url = reverse('device-list')
        response = self.client.post(url, {
            'organization': str(self.organization.pk),
            'branch': str(self.branch.pk),
            'customer_id': str(customer.pk),
            'name': 'Jane iPhone',
            'brand_id': str(self.brand_b.pk),
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('brand', response.data)
        self.assertFalse(Device.objects.filter(name='Jane iPhone').exists())

    def test_device_create_with_own_brand_accepted(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='Jane',
            last_name='Smith',
        )
        url = reverse('device-list')
        response = self.client.post(url, {
            'organization': str(self.organization.pk),
            'branch': str(self.branch.pk),
            'customer_id': str(customer.pk),
            'name': 'Jane Samsung',
            'brand_id': str(self.brand_a.pk),
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        device = Device.objects.get(name='Jane Samsung')
        self.assertEqual(device.brand, self.brand_a)
        self.assertEqual(device.organization, self.organization)
