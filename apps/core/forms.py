"""
Shared ModelForm support for centralized upload validation.

Any ModelForm whose model has FileField/ImageField values must mix in
``UploadPolicyMixin`` so every uploaded file is validated (size,
extension, content, image decoding/dimensions, filename sanitization)
before persistence. Per-field overrides use the ``upload_policies``
mapping; defaults follow the field kind (ImageField -> image profile,
FileField -> document profile).
"""

from django.core.exceptions import FieldDoesNotExist
from django.db import models as db_models

from .file_validation import (
    DOCUMENT_EXTENSIONS,
    IMAGE_EXTENSIONS,
    validate_upload_django,
)


class TenantFormKwargsMixin:
    """
    Accepts and discards ``organization``/``branch`` keyword arguments that
    tenant-scoped Create/Update views inject via ``get_form_kwargs``. The
    views assign these values to ``form.instance`` themselves; forms must
    not treat them as fields.
    """

    def __init__(self, *args, organization=None, branch=None, **kwargs):
        super().__init__(*args, **kwargs)


class UploadPolicyMixin:
    """
    Validates uploaded files on bound ModelForms via the shared policy.
    """

    upload_policies = {}

    def _upload_model_field(self, name):
        model = self._meta.model
        if model is None:
            return None
        try:
            return model._meta.get_field(name)
        except FieldDoesNotExist:
            return None

    def _apply_upload_policies(self):
        for name in list(self.fields):
            model_field = self._upload_model_field(name)
            if not isinstance(model_field, db_models.FileField):
                continue

            uploaded = self.cleaned_data.get(name)
            if not uploaded:
                continue

            policy = dict(self.upload_policies.get(name, {}))
            is_image = isinstance(model_field, db_models.ImageField)
            if is_image:
                policy.setdefault("allowed_extensions", IMAGE_EXTENSIONS)
                policy.setdefault("max_size_mb", 5)
            else:
                policy.setdefault("allowed_extensions", DOCUMENT_EXTENSIONS)
                policy.setdefault("max_size_mb", 10)

            try:
                validate_upload_django(uploaded, **policy)
            except Exception as exc:
                self.add_error(name, exc)

    def clean(self):
        cleaned_data = super().clean()
        if not self.is_bound:
            return cleaned_data
        self._apply_upload_policies()
        return self.cleaned_data
