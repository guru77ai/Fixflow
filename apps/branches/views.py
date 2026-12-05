"""
Views for the branches application.
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils.translation import gettext_lazy as _
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from .models import Branch, BranchUserAccess
from .forms import BranchForm
from .services import BranchService
from .selectors import BranchSelector
from apps.core import tenant
from apps.core.api_base import TenantAPIView


# Frontend Views

@login_required
def branch_select_view(request):
    """
    Branch selection view for users with access to multiple branches.
    """
    # Must have organization context
    if not hasattr(request, 'organization') or not request.organization:
        messages.error(request, _('Please select an organization first.'))
        return redirect('organization_select')
    
    selector = BranchSelector(request)
    branches = selector.get_user_branches()
    
    if not branches:
        messages.error(request, _('You do not have access to any branch in this organization.'))
        return redirect('dashboard')
    
    if request.method == 'POST':
        branch_id = request.POST.get('branch_id')
        if branch_id:
            # Validate branch belongs to user
            branch = next((b for b in branches if str(b['id']) == branch_id), None)
            if branch:
                request.session['branch_id'] = branch_id
                messages.success(request, _('Branch selected successfully.'))
                return redirect('dashboard')
        messages.error(request, _('Please select a valid branch.'))
    
    context = {
        'page_title': _('Select Branch'),
        'branches': branches,
        'organization': request.organization,
    }
    
    return render(request, 'branches/select.html', context)


@login_required
def branch_list_view(request):
    """
    List all branches.
    """
    selector = BranchSelector(request)
    branches = selector.get_branches()
    
    context = {
        'page_title': _('Branches'),
        'branches': branches,
    }
    
    return render(request, 'branches/list.html', context)


@login_required
def branch_create_view(request):
    """
    Create a new branch (organization administrators only).
    """
    if not tenant.can_manage_branches(request.user, getattr(request, 'organization', None)):
        messages.error(request, _('Branch administration privileges required.'))
        return redirect('branch_list')

    if request.method == 'POST':
        form = BranchForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            branch = form.save()
            messages.success(request, _('Branch created successfully.'))
            return redirect('branch_list')
    else:
        form = BranchForm(user=request.user)
    
    context = {
        'page_title': _('Create Branch'),
        'form': form,
    }
    
    return render(request, 'branches/create.html', context)


@login_required
def branch_detail_view(request, pk):
    """
    View branch details.
    """
    branch = get_object_or_404(Branch, pk=pk)
    selector = BranchSelector(request)
    branch_data = selector.get_branch(branch.id)
    
    if not branch_data:
        messages.error(request, _('You do not have access to this branch.'))
        return redirect('branch_list')
    
    context = {
        'page_title': branch.name,
        'branch': branch_data,
    }
    
    return render(request, 'branches/detail.html', context)


@login_required
def branch_edit_view(request, pk):
    """
    Edit a branch.
    """
    branch = get_object_or_404(Branch, pk=pk)
    selector = BranchSelector(request)
    
    if not tenant.can_manage_branches(request.user, branch.organization):
        messages.error(request, _('Branch administration privileges required.'))
        return redirect('branch_list')
    
    if request.method == 'POST':
        form = BranchForm(request.POST, request.FILES, instance=branch, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, _('Branch updated successfully.'))
            return redirect('branch_detail', pk=branch.id)
    else:
        form = BranchForm(instance=branch, user=request.user)
    
    context = {
        'page_title': _('Edit Branch'),
        'branch': branch,
        'form': form,
    }
    
    return render(request, 'branches/edit.html', context)


@login_required
def branch_delete_view(request, pk):
    """
    Delete a branch.
    """
    branch = get_object_or_404(Branch, pk=pk)
    selector = BranchSelector(request)
    
    if not tenant.can_manage_branches(request.user, branch.organization):
        messages.error(request, _('Branch administration privileges required.'))
        return redirect('branch_list')
    
    if request.method == 'POST':
        # Soft delete
        branch.is_active = False
        branch.save()
        messages.success(request, _('Branch deleted successfully.'))
        return redirect('branch_list')
    
    context = {
        'page_title': _('Delete Branch'),
        'branch': branch,
    }
    
    return render(request, 'branches/delete.html', context)


# API Views

class BranchListAPIView(TenantAPIView):
    """
    API endpoint for listing branches.
    """
    
    def get(self, request):
        selector = BranchSelector(request)
        branches = selector.get_branches()
        return Response(branches)
    
    def post(self, request):
        service = BranchService(request)
        branch = service.create_branch(request.data)
        if branch:
            return Response(branch, status=status.HTTP_201_CREATED)
        return Response(
            {'error': 'You do not have permission to create branches in this organization.'},
            status=status.HTTP_403_FORBIDDEN
        )


class BranchDetailAPIView(TenantAPIView):
    """
    API endpoint for branch details.
    """
    
    def get(self, request, pk):
        selector = BranchSelector(request)
        branch = selector.get_branch(pk)
        if branch:
            return Response(branch)
        return Response({'error': 'Branch not found or access denied'}, status=status.HTTP_404_NOT_FOUND)
    
    def put(self, request, pk):
        service = BranchService(request)
        branch = service.update_branch(pk, request.data)
        if branch:
            return Response(branch)
        return Response({'error': 'Branch not found or access denied'}, status=status.HTTP_404_NOT_FOUND)
    
    def patch(self, request, pk):
        service = BranchService(request)
        branch = service.update_branch(pk, request.data, partial=True)
        if branch:
            return Response(branch)
        return Response({'error': 'Branch not found or access denied'}, status=status.HTTP_404_NOT_FOUND)
    
    def delete(self, request, pk):
        service = BranchService(request)
        success = service.delete_branch(pk)
        if success:
            return Response({'message': 'Branch deleted successfully'})
        return Response({'error': 'Branch not found or access denied'}, status=status.HTTP_404_NOT_FOUND)
