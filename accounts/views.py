from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.sessions.models import Session
from django.utils import timezone
from notifications.services import create_notification

from payments.models import Invoice, Payment, Refund

from .decorators import role_required
from .forms import (
    AdminLoginForm,
    StaffLoginForm,
    AgentLoginForm,
    StaffCreateForm,
    AgentCreateForm,
    CreditAllocationForm,
)
from .models import UserProfile, StaffProfile, AgentProfile, CreditAllocationHistory


def landing_page(request):
    return render(request, 'landing.html')


def portal_select_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard_router')
    return render(request, 'accounts/home.html')


def _handle_role_login(request, form_class, required_role, template_name, redirect_name):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard_router')

    form = form_class(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        username = form.cleaned_data['username']
        password = form.cleaned_data['password']

        # Check if the user is explicitly blocked before authenticating
        # so we can show them the dedicated Blocked Page
        try:
            user_obj = User.objects.get(username=username)
            if hasattr(user_obj, 'user_profile') and user_obj.user_profile.is_blocked:
                return render(request, 'accounts/blocked.html')
        except User.DoesNotExist:
            pass

        user = authenticate(request, username=username, password=password)

        if not user:
            messages.error(request, "Invalid username or password.")
            return render(request, template_name, {'form': form})

        profile = getattr(user, 'user_profile', None)
        if not profile:
            messages.error(request, "User profile not found.")
            return render(request, template_name, {'form': form})

        if profile.role != required_role:
            messages.error(request, f"This account is not allowed in {required_role.title()} Portal.")
            return render(request, template_name, {'form': form})

        if profile.is_blocked:
            messages.error(request, "Your account is blocked. Contact admin.")
            return render(request, template_name, {'form': form})

        if required_role == 'AGENT':
            agent_profile = getattr(profile, 'agent_profile', None)
            if not profile.is_approved or not agent_profile or not agent_profile.is_active:
                messages.error(request, "Your agent account is not approved or inactive.")
                return render(request, template_name, {'form': form})

        if required_role == 'STAFF':
            staff_profile = getattr(profile, 'staff_profile', None)
            if not staff_profile or not staff_profile.active_status:
                messages.error(request, "Your staff account is inactive.")
                return render(request, template_name, {'form': form})

        if not user.is_active:
            messages.error(request, "Your account is inactive.")
            return render(request, template_name, {'form': form})

        login(request, user)
        messages.success(request, f"Welcome, {user.get_full_name() or user.username}!")
        return redirect(redirect_name)

    return render(request, template_name, {'form': form})


def admin_login_view(request):
    return _handle_role_login(
        request=request,
        form_class=AdminLoginForm,
        required_role='ADMIN',
        template_name='accounts/admin_login.html',
        redirect_name='accounts:admin_dashboard'
    )


def staff_login_view(request):
    return _handle_role_login(
        request=request,
        form_class=StaffLoginForm,
        required_role='STAFF',
        template_name='accounts/staff_login.html',
        redirect_name='accounts:staff_dashboard'
    )


def agent_login_view(request):
    return _handle_role_login(
        request=request,
        form_class=AgentLoginForm,
        required_role='AGENT',
        template_name='accounts/agent_login.html',
        redirect_name='accounts:agent_dashboard'
    )


@login_required
def logout_view(request):
    logout(request)
    messages.success(request, "Logged out successfully.")
    return redirect('accounts:landing')


@login_required
def dashboard_router(request):
    if not request.user.is_active:
        messages.error(request, "Your account has been securely deactivated.")
        request.session.flush()
        return redirect('accounts:landing')

    try:
        profile = request.user.user_profile
        profile.refresh_from_db()
    except:
        messages.error(request, "User profile not found.")
        request.session.flush()
        return redirect('accounts:home')

    if profile.is_blocked:
        messages.error(request, "Your account is blocked.")
        request.session.flush()
        return redirect('accounts:home')

    if profile.role == 'ADMIN':
        return redirect('accounts:admin_dashboard')
    if profile.role == 'STAFF':
        return redirect('accounts:staff_dashboard')
    if profile.role == 'AGENT':
        return redirect('accounts:agent_dashboard')

    messages.error(request, "Invalid role.")
    return redirect('accounts:logout')


@role_required(['ADMIN'])
def admin_dashboard(request):
    total_agents = AgentProfile.objects.count()
    approved_agents = AgentProfile.objects.filter(user_profile__is_approved=True).count()
    blocked_agents = AgentProfile.objects.filter(user_profile__is_blocked=True).count()

    total_staff = StaffProfile.objects.count()
    active_staff = StaffProfile.objects.filter(active_status=True).count()

    total_credit_limit = (AgentProfile.objects.aggregate(total=Sum('credit_limit'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_credit_used = (AgentProfile.objects.aggregate(total=Sum('credit_used'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))

    total_invoices = Invoice.objects.count()
    total_payments = (Payment.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_refunds = (Refund.objects.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))

    recent_agents = AgentProfile.objects.select_related('user_profile__user').order_by('-created_at')[:5]
    recent_staff = StaffProfile.objects.select_related('user_profile__user').order_by('-created_at')[:5]

    context = {
        'total_agents': total_agents,
        'approved_agents': approved_agents,
        'blocked_agents': blocked_agents,
        'total_staff': total_staff,
        'active_staff': active_staff,
        'total_credit_limit': total_credit_limit,
        'total_credit_used': total_credit_used,
        'total_invoices': total_invoices,
        'total_payments': total_payments,
        'total_refunds': total_refunds,
        'recent_agents': recent_agents,
        'recent_staff': recent_staff,
    }
    return render(request, 'accounts/admin_dashboard.html', context)


@role_required(['STAFF'])
def staff_dashboard(request):
    from operations.models import Booking
    from payments.models import Refund, Payment

    staff_profile = get_object_or_404(StaffProfile, user_profile=request.user.user_profile)

    total_bookings = Booking.objects.count()
    confirmed_bookings = Booking.objects.filter(booking_status='CONFIRMED').count()
    completed_bookings = Booking.objects.filter(booking_status='COMPLETED').count()
    cancelled_bookings = Booking.objects.filter(booking_status='CANCELLED').count()

    total_payments = (Payment.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_refunds = (Refund.objects.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))

    recent_bookings = Booking.objects.select_related(
        'agent', 'schedule', 'schedule__flight',
        'schedule__flight__origin', 'schedule__flight__destination'
    ).order_by('-booked_at')[:8]

    context = {
        'staff_profile': staff_profile,
        'total_bookings': total_bookings,
        'confirmed_bookings': confirmed_bookings,
        'completed_bookings': completed_bookings,
        'cancelled_bookings': cancelled_bookings,
        'total_payments': total_payments,
        'total_refunds': total_refunds,
        'recent_bookings': recent_bookings,
    }
    return render(request, 'accounts/staff_dashboard.html', context)


@role_required(['AGENT'])
def agent_dashboard(request):
    agent_profile = get_object_or_404(AgentProfile, user_profile=request.user.user_profile)
    context = {
        'agent_profile': agent_profile,
        'available_credit': agent_profile.available_credit,
        'credit_usage_percent': agent_profile.credit_usage_percent,
    }
    return render(request, 'accounts/agent_dashboard.html', context)


@role_required(['ADMIN'])
@transaction.atomic
def create_staff(request):
    form = StaffCreateForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        user = User.objects.create_user(
            username=form.cleaned_data['username'],
            password=form.cleaned_data['password'],
            first_name=form.cleaned_data['first_name'],
            last_name=form.cleaned_data['last_name'],
            email=form.cleaned_data['email'],
            is_active=True,
        )

        user_profile = UserProfile.objects.create(
            user=user,
            role='STAFF',
            phone=form.cleaned_data['phone'],
            is_approved=True,
            is_blocked=False,
        )

        staff = form.save(commit=False)
        staff.user_profile = user_profile
        staff.save()

        messages.success(request, "Staff created successfully.")
        return redirect('accounts:staff_list')

    return render(request, 'accounts/create_staff.html', {'form': form})


@role_required(['ADMIN'])
@transaction.atomic
def create_agent(request):
    form = AgentCreateForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        user = User.objects.create_user(
            username=form.cleaned_data['username'],
            password=form.cleaned_data['password'],
            first_name=form.cleaned_data['first_name'],
            last_name=form.cleaned_data['last_name'],
            email=form.cleaned_data['email'],
            is_active=True,
        )

        user_profile = UserProfile.objects.create(
            user=user,
            role='AGENT',
            phone=form.cleaned_data['phone'],
            is_approved=False,
            is_blocked=False,
        )

        agent = form.save(commit=False)
        agent.user_profile = user_profile
        agent.credit_used = Decimal('0.00')
        agent.approved_by = request.user
        agent.save()
        create_notification(
        user=agent.user_profile.user,
        title='Agent Account Approved',
        message='Your agent account has been approved. You can now log in to the agent portal.',
        notification_type='SYSTEM',
        related_object_type='AgentProfile',
        related_object_id=agent.id,
    )

        messages.success(request, "Agent created successfully. Approve the agent to allow login.")
        return redirect('accounts:agent_list')

    return render(request, 'accounts/create_agent.html', {'form': form})


@role_required(['ADMIN'])
def staff_list(request):
    staffs = StaffProfile.objects.select_related('user_profile__user').order_by('-created_at')
    return render(request, 'accounts/staff_list.html', {'staffs': staffs})


@role_required(['ADMIN'])
def agent_list(request):
    agents = AgentProfile.objects.select_related('user_profile__user').order_by('-created_at')
    return render(request, 'accounts/agent_list.html', {'agents': agents})


@role_required(['ADMIN'])
@transaction.atomic
def approve_agent(request, agent_id):
    agent = get_object_or_404(AgentProfile, id=agent_id)

    agent.user_profile.is_approved = True
    agent.user_profile.save()

    agent.approval_date = agent.approval_date or agent.created_at
    agent.approved_by = request.user
    agent.is_active = True
    agent.save()
    create_notification(
        user=agent.user_profile.user,
        title='Agent Account Blocked',
        message='Your account has been blocked by admin. Please contact support or admin.',
        notification_type='SYSTEM',
        related_object_type='AgentProfile',
        related_object_id=agent.id,
    )

    messages.success(request, f"{agent.agency_name} approved successfully.")
    return redirect('accounts:agent_list')


@role_required(['ADMIN'])
@transaction.atomic
def block_agent(request, agent_id):
    agent = get_object_or_404(AgentProfile, id=agent_id)
    agent.user_profile.is_blocked = True
    agent.user_profile.save()
    agent.is_active = False
    agent.save()
    
    # Freeze the Django user account to instantly drop active sessions
    user = agent.user_profile.user
    user.is_active = False
    user.save()

    # Physically destroy all active session cookies in the database for this user
    # so they can't sit idle and resume after being unblocked
    [s.delete() for s in Session.objects.filter(expire_date__gte=timezone.now()) 
     if str(user.pk) == str(s.get_decoded().get('_auth_user_id'))]

    messages.warning(request, f"{agent.agency_name} has been blocked.")
    return redirect('accounts:agent_list')


@role_required(['ADMIN'])
@transaction.atomic
def unblock_agent(request, agent_id):
    agent = get_object_or_404(AgentProfile, id=agent_id)
    agent.user_profile.is_blocked = False
    agent.user_profile.save()
    agent.is_active = True
    agent.save()
    
    # Unfreeze the Django user account to restore access
    user = agent.user_profile.user
    user.is_active = True
    user.save()

    messages.success(request, f"{agent.agency_name} has been unblocked.")
    return redirect('accounts:agent_list')


@role_required(['ADMIN'])
@transaction.atomic
def allocate_credit(request, agent_id):
    agent = get_object_or_404(AgentProfile, id=agent_id)

    form = CreditAllocationForm(
        request.POST or None,
        initial={'new_credit_limit': agent.credit_limit}
    )

    if request.method == 'POST' and form.is_valid():
        previous_limit = agent.credit_limit
        new_limit = form.cleaned_data['new_credit_limit']
        note = form.cleaned_data['note']

        agent.credit_limit = new_limit
        agent.save()

        CreditAllocationHistory.objects.create(
            agent=agent,
            amount_allocated=new_limit - previous_limit,
            previous_limit=previous_limit,
            new_limit=new_limit,
            note=note,
            allocated_by=request.user,
        )

        messages.success(request, f"Credit updated successfully for {agent.agency_name}.")
        return redirect('accounts:agent_list')

    return render(request, 'accounts/allocate_credit.html', {
        'agent': agent,
        'form': form,
    })


@role_required(['ADMIN'])
def agent_credit_history(request, agent_id):
    agent = get_object_or_404(AgentProfile, id=agent_id)
    histories = agent.credit_allocations.select_related('allocated_by').order_by('-allocation_date')

    return render(request, 'accounts/agent_credit_history.html', {
        'agent': agent,
        'histories': histories,
    })