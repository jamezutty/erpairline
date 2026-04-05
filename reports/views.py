from decimal import Decimal
from notifications.services import create_notification
from django.db.models import Sum
from django.shortcuts import get_object_or_404

from accounts.decorators import role_required

from operations.models import Booking, FlightSchedule
from payments.models import Refund, AgentCreditPayment
from accounting.models import (
    DeferredRevenue,
    RecognizedRevenue,
    AgentCommission,
    ExpenseEntry,
    JournalEntry,
    GLAccount,
)

from .utils import render_to_pdf, export_to_excel


@role_required(['ADMIN'])
def deferred_revenue_pdf(request):
    items = DeferredRevenue.objects.select_related(
        'booking', 'schedule', 'schedule__flight', 'agent'
    ).order_by('-created_at')

    context = {
        'title': 'Deferred Revenue Report',
        'items': items,
        'total_deferred': items.aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),
        'total_recognized': items.aggregate(total=Sum('recognized_amount'))['total'] or Decimal('0.00'),
    }
    return render_to_pdf('reports/pdf/deferred_revenue_pdf.html', context, 'deferred_revenue_report.pdf')


@role_required(['ADMIN'])
def deferred_revenue_excel(request):
    items = DeferredRevenue.objects.select_related(
        'booking', 'schedule', 'schedule__flight', 'agent'
    ).order_by('-created_at')

    headers = ['Booking Ref', 'Flight No', 'Flight Name', 'Class', 'Agent', 'Amount', 'Recognized', 'Remaining', 'Status']
    rows = []

    for item in items:
        rows.append([
            item.booking.booking_reference,
            item.schedule.flight.flight_number,
            item.schedule.flight.flight_name or '',
            item.booking.get_flight_class_display(),
            item.agent.agency_name,
            float(item.amount),
            float(item.recognized_amount),
            float(item.remaining_amount),
            item.status,
        ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='deferred_revenue_report.xlsx',
        sheet_name='Deferred Revenue'
    )


@role_required(['ADMIN'])
def recognized_revenue_pdf(request):
    items = RecognizedRevenue.objects.select_related(
        'booking', 'schedule', 'schedule__flight', 'agent'
    ).order_by('-recognition_date')

    context = {
        'title': 'Recognized Revenue Report',
        'items': items,
        'total_recognized': items.aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),
    }
    return render_to_pdf('reports/pdf/recognized_revenue_pdf.html', context, 'recognized_revenue_report.pdf')


@role_required(['ADMIN'])
def recognized_revenue_excel(request):
    items = RecognizedRevenue.objects.select_related(
        'booking', 'schedule', 'schedule__flight', 'agent'
    ).order_by('-recognition_date')

    headers = ['Booking Ref', 'Flight No', 'Flight Name', 'Class', 'Agent', 'Route', 'Amount', 'Recognition Date']
    rows = []

    for item in items:
        rows.append([
            item.booking.booking_reference,
            item.schedule.flight.flight_number,
            item.schedule.flight.flight_name or '',
            item.booking.get_flight_class_display(),
            item.agent.agency_name,
            item.route_snapshot,
            float(item.amount),
            item.recognition_date.strftime('%Y-%m-%d %H:%M:%S'),
        ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='recognized_revenue_report.xlsx',
        sheet_name='Recognized Revenue'
    )


@role_required(['ADMIN', 'AGENT'])
def commission_report_pdf(request):
    commissions = AgentCommission.objects.select_related(
        'booking', 'agent'
    ).order_by('-calculated_on')

    if request.user.user_profile.role == 'AGENT':
        commissions = commissions.filter(agent=request.user.user_profile.agent_profile)

    context = {
        'title': 'Commission Report',
        'items': commissions,
        'total_commission': commissions.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00'),
    }
    return render_to_pdf('reports/pdf/commission_report_pdf.html', context, 'commission_report.pdf')


@role_required(['ADMIN', 'AGENT'])
def commission_report_excel(request):
    commissions = AgentCommission.objects.select_related(
        'booking', 'agent'
    ).order_by('-calculated_on')

    if request.user.user_profile.role == 'AGENT':
        commissions = commissions.filter(agent=request.user.user_profile.agent_profile)

    headers = ['Booking Ref', 'Agent', 'Commission %', 'Commission Amount', 'Status', 'Calculated On']
    rows = []

    for item in commissions:
        rows.append([
            item.booking.booking_reference,
            item.agent.agency_name,
            float(item.commission_percent),
            float(item.commission_amount),
            item.status,
            item.calculated_on.strftime('%Y-%m-%d %H:%M:%S'),
        ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='commission_report.xlsx',
        sheet_name='Commission Report'
    )


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def refund_report_pdf(request):
    refunds = Refund.objects.select_related(
        'booking', 'invoice', 'payment', 'processed_by'
    ).order_by('-refund_date')

    if request.user.user_profile.role == 'AGENT':
        refunds = refunds.filter(booking__agent=request.user.user_profile.agent_profile)

    context = {
        'title': 'Refund Report',
        'items': refunds,
        'total_refunds': refunds.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00'),
    }
    return render_to_pdf('reports/pdf/refund_report_pdf.html', context, 'refund_report.pdf')


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def refund_report_excel(request):
    refunds = Refund.objects.select_related(
        'booking', 'invoice', 'payment', 'processed_by'
    ).order_by('-refund_date')

    if request.user.user_profile.role == 'AGENT':
        refunds = refunds.filter(booking__agent=request.user.user_profile.agent_profile)

    headers = ['Booking Ref', 'Invoice No', 'Refund Amount', 'Refund Type', 'Status', 'Reason', 'Transaction ID', 'Date']
    rows = []

    for item in refunds:
        rows.append([
            item.booking.booking_reference,
            item.invoice.invoice_number if item.invoice else '',
            float(item.refund_amount),
            item.refund_type,
            item.status,
            item.refund_reason or '',
            item.transaction_id or '',
            item.refund_date.strftime('%Y-%m-%d %H:%M:%S'),
        ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='refund_report.xlsx',
        sheet_name='Refund Report'
    )


@role_required(['ADMIN'])
def journal_entries_excel(request):
    entries = JournalEntry.objects.prefetch_related('lines__gl_account').order_by('-entry_date', '-id')

    headers = ['Entry No', 'Date', 'Description', 'Reference Type', 'Reference ID', 'Account', 'Debit', 'Credit', 'Narration']
    rows = []

    for entry in entries:
        for line in entry.lines.all():
            rows.append([
                entry.entry_number,
                str(entry.entry_date),
                entry.description,
                entry.reference_type or '',
                entry.reference_id or '',
                f"{line.gl_account.account_code} - {line.gl_account.account_name}",
                float(line.debit_amount),
                float(line.credit_amount),
                line.narration or '',
            ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='journal_entries.xlsx',
        sheet_name='Journal Entries'
    )


@role_required(['ADMIN'])
def trial_balance_pdf(request):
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
        'title': 'Trial Balance Report',
        'rows': rows,
        'total_debit': total_debit,
        'total_credit': total_credit,
    }
    return render_to_pdf('reports/pdf/trial_balance_pdf.html', context, 'trial_balance_report.pdf')


@role_required(['ADMIN'])
def trial_balance_excel(request):
    accounts = GLAccount.objects.all().order_by('account_code')

    headers = ['Account Code', 'Account Name', 'Debit', 'Credit']
    rows = []

    for account in accounts:
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        if debit != 0 or credit != 0:
            rows.append([
                account.account_code,
                account.account_name,
                float(debit),
                float(credit),
            ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='trial_balance_report.xlsx',
        sheet_name='Trial Balance'
    )


@role_required(['ADMIN'])
def profit_and_loss_pdf(request):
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

    context = {
        'title': 'Profit and Loss Report',
        'income_rows': income_rows,
        'expense_rows': expense_rows,
        'total_income': total_income,
        'total_expenses': total_expenses,
        'net_profit': total_income - total_expenses,
    }
    return render_to_pdf('reports/pdf/profit_and_loss_pdf.html', context, 'profit_and_loss_report.pdf')


@role_required(['ADMIN'])
def profit_and_loss_excel(request):
    income_accounts = GLAccount.objects.filter(account_type='INCOME')
    expense_accounts = GLAccount.objects.filter(account_type='EXPENSE')

    headers = ['Section', 'Account Code', 'Account Name', 'Amount']
    rows = []

    for account in income_accounts:
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        balance = credit - debit
        if balance != 0:
            rows.append(['Income', account.account_code, account.account_name, float(balance)])

    for account in expense_accounts:
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        balance = debit - credit
        if balance != 0:
            rows.append(['Expense', account.account_code, account.account_name, float(balance)])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='profit_and_loss_report.xlsx',
        sheet_name='Profit and Loss'
    )


@role_required(['ADMIN'])
def balance_sheet_pdf(request):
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
        'title': 'Balance Sheet Report',
        'asset_rows': asset_rows,
        'liability_rows': liability_rows,
        'equity_rows': equity_rows,
        'total_assets': total_assets,
        'total_liabilities': total_liabilities,
        'total_equity': total_equity,
    }
    return render_to_pdf('reports/pdf/balance_sheet_pdf.html', context, 'balance_sheet_report.pdf')


@role_required(['ADMIN'])
def balance_sheet_excel(request):
    headers = ['Section', 'Account Code', 'Account Name', 'Amount']
    rows = []

    for account in GLAccount.objects.filter(account_type='ASSET').order_by('account_code'):
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        balance = debit - credit
        if balance != 0:
            rows.append(['Asset', account.account_code, account.account_name, float(balance)])

    for account in GLAccount.objects.filter(account_type='LIABILITY').order_by('account_code'):
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        balance = credit - debit
        if balance != 0:
            rows.append(['Liability', account.account_code, account.account_name, float(balance)])

    for account in GLAccount.objects.filter(account_type='EQUITY').order_by('account_code'):
        credit = account.journal_lines.aggregate(total=Sum('credit_amount'))['total'] or Decimal('0.00')
        debit = account.journal_lines.aggregate(total=Sum('debit_amount'))['total'] or Decimal('0.00')
        balance = credit - debit
        if balance != 0:
            rows.append(['Equity', account.account_code, account.account_name, float(balance)])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='balance_sheet_report.xlsx',
        sheet_name='Balance Sheet'
    )


@role_required(['ADMIN'])
def route_profitability_excel(request):
    route_map = {}

    recognized_rows = RecognizedRevenue.objects.select_related('schedule', 'schedule__flight', 'agent')
    for row in recognized_rows:
        route = row.route_snapshot or f"{row.schedule.flight.origin.code} - {row.schedule.flight.destination.code}"
        route_map.setdefault(route, {'recognized_revenue': Decimal('0.00'), 'commission': Decimal('0.00'), 'expenses': Decimal('0.00')})
        route_map[route]['recognized_revenue'] += row.amount

    for commission in AgentCommission.objects.select_related('booking__schedule__flight'):
        route = f"{commission.booking.schedule.flight.origin.code} - {commission.booking.schedule.flight.destination.code}"
        route_map.setdefault(route, {'recognized_revenue': Decimal('0.00'), 'commission': Decimal('0.00'), 'expenses': Decimal('0.00')})
        route_map[route]['commission'] += commission.commission_amount

    for expense in ExpenseEntry.objects.select_related('schedule__flight'):
        if expense.route:
            route = expense.route
        elif expense.schedule:
            route = f"{expense.schedule.flight.origin.code} - {expense.schedule.flight.destination.code}"
        else:
            route = 'Unassigned'
        route_map.setdefault(route, {'recognized_revenue': Decimal('0.00'), 'commission': Decimal('0.00'), 'expenses': Decimal('0.00')})
        route_map[route]['expenses'] += expense.amount

    headers = ['Route', 'Recognized Revenue', 'Commission', 'Expenses', 'Profit / Loss']
    rows = []

    for route, values in route_map.items():
        profit = values['recognized_revenue'] - values['commission'] - values['expenses']
        rows.append([
            route,
            float(values['recognized_revenue']),
            float(values['commission']),
            float(values['expenses']),
            float(profit),
        ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='route_profitability_report.xlsx',
        sheet_name='Route Profitability'
    )


@role_required(['ADMIN'])
def flight_profitability_excel(request):
    headers = ['Flight No', 'Flight Name', 'Route', 'Departure', 'Status', 'Recognized Revenue', 'Commission', 'Expenses', 'Profit / Loss']
    rows = []

    all_schedules = FlightSchedule.objects.select_related('flight', 'flight__origin', 'flight__destination').all()

    for schedule in all_schedules:
        recognized = RecognizedRevenue.objects.filter(schedule=schedule).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        commissions = AgentCommission.objects.filter(booking__schedule=schedule).aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
        expenses = ExpenseEntry.objects.filter(schedule=schedule).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        profit = recognized - commissions - expenses

        rows.append([
            schedule.flight.flight_number,
            schedule.flight.flight_name or '',
            f"{schedule.flight.origin.code} - {schedule.flight.destination.code}",
            schedule.departure_datetime.strftime('%Y-%m-%d %H:%M:%S'),
            schedule.status,
            float(recognized),
            float(commissions),
            float(expenses),
            float(profit),
        ])

    return export_to_excel(
        headers=headers,
        rows=rows,
        filename='flight_profitability_report.xlsx',
        sheet_name='Flight Profitability'
    )


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def ticket_pdf(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related(
            'agent',
            'schedule',
            'schedule__flight',
            'schedule__flight__origin',
            'schedule__flight__destination'
        ).prefetch_related('booking_passengers__passenger'),
        id=booking_id
    )

    if request.user.user_profile.role == 'AGENT':
        if booking.agent != request.user.user_profile.agent_profile:
            return render_to_pdf('reports/pdf/access_denied_pdf.html', {}, 'access_denied.pdf')

    context = {
        'booking': booking,
        'passengers': booking.booking_passengers.all(),
    }
    return render_to_pdf('reports/pdf/ticket_pdf.html', context, f'ticket_{booking.booking_reference}.pdf')


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def challan_pdf(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related(
            'agent',
            'schedule',
            'schedule__flight',
            'schedule__flight__origin',
            'schedule__flight__destination'
        ).prefetch_related('booking_passengers__passenger'),
        id=booking_id
    )

    if request.user.user_profile.role == 'AGENT':
        if booking.agent != request.user.user_profile.agent_profile:
            return render_to_pdf('reports/pdf/access_denied_pdf.html', {}, 'access_denied.pdf')

    context = {
        'booking': booking,
    }
    return render_to_pdf('reports/pdf/challan_pdf.html', context, f'challan_{booking.booking_reference}.pdf')

@role_required(['ADMIN', 'STAFF', 'AGENT'])
def credit_challan_pdf(request, payment_id):
    payment = get_object_or_404(
        AgentCreditPayment.objects.select_related('agent'),
        id=payment_id
    )

    if request.user.user_profile.role == 'AGENT':
        if payment.agent != request.user.user_profile.agent_profile:
            return render_to_pdf('reports/pdf/access_denied_pdf.html', {}, 'access_denied.pdf')

    context = {
        'payment': payment,
    }
    return render_to_pdf('reports/pdf/credit_challan_pdf.html', context, f'credit_challan_{payment.transaction_id}.pdf')