from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum, Count
from django.shortcuts import render, redirect, get_object_or_404
from notifications.services import create_notification

from accounts.decorators import role_required

from operations.models import Booking, FlightSchedule
from payments.models import Refund

from .forms import ExpenseEntryForm
from .models import (
    GLAccount,
    JournalEntry,
    DeferredRevenue,
    RecognizedRevenue,
    AgentCommission,
    ExpenseEntry,
)
from .services import (
    seed_default_gl_accounts,
    post_expense_financials,
    mark_commission_paid_service,
)


@role_required(['ADMIN'])
def seed_gl_accounts_view(request):
    seed_default_gl_accounts()
    messages.success(request, "Default GL accounts created successfully.")
    return redirect('accounting:gl_account_list')


@role_required(['ADMIN'])
def gl_account_list(request):
    accounts = GLAccount.objects.all().order_by('account_code')
    return render(request, 'accounting/gl_account_list.html', {'accounts': accounts})


@role_required(['ADMIN'])
def journal_entry_list(request):
    entries = JournalEntry.objects.prefetch_related('lines__gl_account').order_by('-entry_date', '-id')
    return render(request, 'accounting/journal_entry_list.html', {'entries': entries})


@role_required(['ADMIN'])
def deferred_revenue_report(request):
    deferred_revenues = DeferredRevenue.objects.select_related(
        'booking',
        'schedule',
        'schedule__flight',
        'agent'
    ).order_by('-created_at')

    total_deferred = deferred_revenues.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_recognized = deferred_revenues.aggregate(total=Sum('recognized_amount'))['total'] or Decimal('0.00')
    total_remaining = total_deferred - total_recognized

    context = {
        'deferred_revenues': deferred_revenues,
        'total_deferred': total_deferred,
        'total_recognized': total_recognized,
        'total_remaining': total_remaining,
    }
    return render(request, 'accounting/deferred_revenue_report.html', context)


@role_required(['ADMIN'])
def recognized_revenue_report(request):
    recognized_revenues = RecognizedRevenue.objects.select_related(
        'booking',
        'schedule',
        'schedule__flight',
        'agent'
    ).order_by('-recognition_date')

    total_recognized = recognized_revenues.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    context = {
        'recognized_revenues': recognized_revenues,
        'total_recognized': total_recognized,
    }
    return render(request, 'accounting/recognized_revenue_report.html', context)


@role_required(['ADMIN', 'AGENT'])
def commission_report(request):
    commissions = AgentCommission.objects.select_related(
        'booking',
        'agent',
        'agent__user_profile__user'
    ).order_by('-calculated_on')

    if request.user.user_profile.role == 'AGENT':
        commissions = commissions.filter(agent=request.user.user_profile.agent_profile)

    total_commission = commissions.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')

    context = {
        'commissions': commissions,
        'total_commission': total_commission,
    }
    return render(request, 'accounting/commission_report.html', context)


@role_required(['ADMIN'])
@transaction.atomic
def mark_commission_paid(request, commission_id):
    commission = get_object_or_404(
        AgentCommission.objects.select_related('booking', 'agent'),
        id=commission_id
    )
    mark_commission_paid_service(commission, created_by=request.user)
    messages.success(request, f"Commission marked as paid for {commission.agent.agency_name}.")
    return redirect('accounting:commission_report')


@role_required(['ADMIN', 'STAFF'])
@transaction.atomic
def create_expense(request):
    form = ExpenseEntryForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        expense = form.save(commit=False)
        expense.entered_by = request.user

        if expense.schedule and not expense.route:
            expense.route = f"{expense.schedule.flight.origin.code} - {expense.schedule.flight.destination.code}"

        expense.save()
        post_expense_financials(expense, created_by=request.user)

        messages.success(request, "Expense entry created successfully.")
        return redirect('accounting:expense_list')

    return render(request, 'accounting/create_expense.html', {'form': form})


@role_required(['ADMIN', 'STAFF'])
def expense_list(request):
    expenses = ExpenseEntry.objects.select_related(
        'category',
        'schedule',
        'schedule__flight',
        'entered_by'
    ).order_by('-expense_date', '-id')

    total_expenses = expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    context = {
        'expenses': expenses,
        'total_expenses': total_expenses,
    }
    return render(request, 'accounting/expense_list.html', context)


@role_required(['ADMIN'])
def trial_balance_report(request):
    accounts = GLAccount.objects.all().order_by('account_code')

    rows = []
    total_debit = Decimal('0.00')
    total_credit = Decimal('0.00')

    for account in accounts:
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')

        if debit != 0 or credit != 0:
            rows.append({
                'account': account,
                'debit': debit,
                'credit': credit,
            })
            total_debit += debit
            total_credit += credit

    context = {
        'rows': rows,
        'total_debit': total_debit,
        'total_credit': total_credit,
    }
    return render(request, 'accounting/trial_balance_report.html', context)


@role_required(['ADMIN'])
def profit_and_loss_report(request):
    income_accounts = GLAccount.objects.filter(account_type='INCOME')
    expense_accounts = GLAccount.objects.filter(account_type='EXPENSE')

    income_rows = []
    expense_rows = []

    total_income = Decimal('0.00')
    total_expenses = Decimal('0.00')

    for account in income_accounts:
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        balance = credit - debit
        if balance != 0:
            income_rows.append({'account': account, 'amount': balance})
            total_income += balance

    for account in expense_accounts:
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        balance = debit - credit
        if balance != 0:
            expense_rows.append({'account': account, 'amount': balance})
            total_expenses += balance

    net_profit = total_income - total_expenses

    context = {
        'income_rows': income_rows,
        'expense_rows': expense_rows,
        'total_income': total_income,
        'total_expenses': total_expenses,
        'net_profit': net_profit,
    }
    return render(request, 'accounting/profit_and_loss_report.html', context)


@role_required(['ADMIN'])
def balance_sheet_report(request):
    asset_accounts = GLAccount.objects.filter(account_type='ASSET')
    liability_accounts = GLAccount.objects.filter(account_type='LIABILITY')
    equity_accounts = GLAccount.objects.filter(account_type='EQUITY')

    asset_rows = []
    liability_rows = []
    equity_rows = []

    total_assets = Decimal('0.00')
    total_liabilities = Decimal('0.00')
    total_equity = Decimal('0.00')

    for account in asset_accounts:
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        balance = debit - credit
        if balance != 0:
            asset_rows.append({'account': account, 'amount': balance})
            total_assets += balance

    for account in liability_accounts:
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        balance = credit - debit
        if balance != 0:
            liability_rows.append({'account': account, 'amount': balance})
            total_liabilities += balance

    for account in equity_accounts:
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        balance = credit - debit
        if balance != 0:
            equity_rows.append({'account': account, 'amount': balance})
            total_equity += balance

    context = {
        'asset_rows': asset_rows,
        'liability_rows': liability_rows,
        'equity_rows': equity_rows,
        'total_assets': total_assets,
        'total_liabilities': total_liabilities,
        'total_equity': total_equity,
    }
    return render(request, 'accounting/balance_sheet_report.html', context)


@role_required(['ADMIN'])
def route_profitability_report(request):
    route_data = []
    route_map = {}

    recognized_rows = RecognizedRevenue.objects.select_related(
        'schedule',
        'schedule__flight',
        'agent'
    )

    for row in recognized_rows:
        route = row.route_snapshot or f"{row.schedule.flight.origin.code} - {row.schedule.flight.destination.code}"
        route_map.setdefault(route, {
            'recognized_revenue': Decimal('0.00'),
            'commission': Decimal('0.00'),
            'expenses': Decimal('0.00'),
        })
        route_map[route]['recognized_revenue'] += row.amount

    for commission in AgentCommission.objects.select_related('booking__schedule__flight', 'agent'):
        route = f"{commission.booking.schedule.flight.origin.code} - {commission.booking.schedule.flight.destination.code}"
        route_map.setdefault(route, {
            'recognized_revenue': Decimal('0.00'),
            'commission': Decimal('0.00'),
            'expenses': Decimal('0.00'),
        })
        route_map[route]['commission'] += commission.commission_amount

    for expense in ExpenseEntry.objects.select_related('schedule__flight', 'category'):
        if expense.route:
            route = expense.route
        elif expense.schedule:
            route = f"{expense.schedule.flight.origin.code} - {expense.schedule.flight.destination.code}"
        else:
            route = 'Unassigned'
        route_map.setdefault(route, {
            'recognized_revenue': Decimal('0.00'),
            'commission': Decimal('0.00'),
            'expenses': Decimal('0.00'),
        })
        route_map[route]['expenses'] += expense.amount

    total_profit = Decimal('0.00')

    for route, values in route_map.items():
        profit = values['recognized_revenue'] - values['commission'] - values['expenses']
        total_profit += profit
        route_data.append({
            'route': route,
            'recognized_revenue': values['recognized_revenue'],
            'commission': values['commission'],
            'expenses': values['expenses'],
            'profit': profit,
        })

    route_data = sorted(route_data, key=lambda x: x['profit'], reverse=True)

    return render(request, 'accounting/route_profitability_report.html', {
        'route_data': route_data,
        'total_profit': total_profit,
    })


@role_required(['ADMIN'])
def flight_profitability_report(request):
    flight_data = []
    schedules = FlightSchedule.objects.select_related('flight', 'flight__origin', 'flight__destination').all()
    total_profit = Decimal('0.00')

    for schedule in schedules:
        recognized = RecognizedRevenue.objects.filter(schedule=schedule).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        commissions = AgentCommission.objects.filter(booking__schedule=schedule).aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
        expenses = ExpenseEntry.objects.filter(schedule=schedule).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

        profit = recognized - commissions - expenses
        total_profit += profit

        flight_data.append({
            'flight_number': schedule.flight.flight_number,
            'route': f"{schedule.flight.origin.code} - {schedule.flight.destination.code}",
            'departure': schedule.departure_datetime,
            'recognized_revenue': recognized,
            'commission': commissions,
            'expenses': expenses,
            'profit': profit,
            'status': schedule.status,
        })

    flight_data = sorted(flight_data, key=lambda x: x['departure'], reverse=True)

    return render(request, 'accounting/flight_profitability_report.html', {
        'flight_data': flight_data,
        'total_profit': total_profit,
    })


@role_required(['ADMIN'])
def admin_analytics_dashboard(request):
    total_bookings = Booking.objects.count()
    confirmed_bookings = Booking.objects.filter(booking_status='CONFIRMED').count()
    completed_bookings = Booking.objects.filter(booking_status='COMPLETED').count()
    cancelled_bookings = Booking.objects.filter(booking_status='CANCELLED').count()

    total_deferred = (DeferredRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_recognized = (RecognizedRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_commission = (AgentCommission.objects.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_expenses = (ExpenseEntry.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_refunds = (Refund.objects.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))

    net_profit = (total_recognized - total_commission - total_expenses - total_refunds).quantize(Decimal('0.01'))

    top_agents = list(
        AgentCommission.objects.values('agent__agency_name')
        .annotate(total_commission=Sum('commission_amount'), total_bookings=Count('booking'))
        .order_by('-total_commission')[:10]
    )

    top_routes = list(
        RecognizedRevenue.objects.values('route_snapshot')
        .annotate(total_revenue=Sum('amount'))
        .order_by('-total_revenue')[:10]
    )

    booking_status_labels = ['Confirmed', 'Completed', 'Cancelled']
    booking_status_values = [confirmed_bookings, completed_bookings, cancelled_bookings]

    finance_labels = ['Deferred', 'Recognized', 'Commission', 'Expenses', 'Refunds']
    finance_values = [
        float(total_deferred),
        float(total_recognized),
        float(total_commission),
        float(total_expenses),
        float(total_refunds),
    ]

    return render(request, 'accounting/admin_analytics_dashboard.html', {
        'total_bookings': total_bookings,
        'confirmed_bookings': confirmed_bookings,
        'completed_bookings': completed_bookings,
        'cancelled_bookings': cancelled_bookings,
        'total_deferred': total_deferred,
        'total_recognized': total_recognized,
        'total_commission': total_commission,
        'total_expenses': total_expenses,
        'total_refunds': total_refunds,
        'net_profit': net_profit,
        'top_agents': top_agents,
        'top_routes': top_routes,
        'booking_status_labels': booking_status_labels,
        'booking_status_values': booking_status_values,
        'finance_labels': finance_labels,
        'finance_values': finance_values,
    })


@role_required(['AGENT'])
def agent_analytics_dashboard(request):
    agent = request.user.user_profile.agent_profile

    bookings = Booking.objects.filter(agent=agent)
    commissions = AgentCommission.objects.filter(agent=agent)
    refunds = Refund.objects.filter(booking__agent=agent)

    total_bookings = bookings.count()
    completed_bookings = bookings.filter(booking_status='COMPLETED').count()
    cancelled_bookings = bookings.filter(booking_status='CANCELLED').count()
    total_sales = (bookings.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_commission = (commissions.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))
    total_refunds = (refunds.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')).quantize(Decimal('0.01'))

    return render(request, 'accounting/agent_analytics_dashboard.html', {
        'agent': agent,
        'total_bookings': total_bookings,
        'completed_bookings': completed_bookings,
        'cancelled_bookings': cancelled_bookings,
        'total_sales': total_sales,
        'total_commission': total_commission,
        'total_refunds': total_refunds,
    })