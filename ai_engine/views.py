from django.contrib import messages
from django.shortcuts import render
from accounts.decorators import role_required

from .chatbot import get_ai_chat_reply
from .summaries import generate_ai_report_summary
from .analytics import get_data_science_dashboard_data


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def ai_dashboard(request):
    return render(request, 'ai_engine/ai_dashboard.html')


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def chatbot_view(request):
    reply = None
    question = None

    if request.method == 'POST':
        question = request.POST.get('question', '').strip()
        if question:
            try:
                reply = get_ai_chat_reply(request.user, question)
            except Exception as e:
                reply = f"AI error: {e}"
        else:
            messages.error(request, "Enter a question.")

    return render(request, 'ai_engine/chatbot.html', {'reply': reply, 'question': question})


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def report_summary_view(request):
    summary = None
    report_type = request.GET.get('report_type', 'PROFIT_LOSS')

    try:
        summary = generate_ai_report_summary(report_type, request.user)
    except Exception as e:
        summary = f"AI summary error: {e}"

    return render(request, 'ai_engine/report_summary.html', {
        'summary': summary,
        'report_type': report_type,
    })


@role_required(['ADMIN', 'STAFF', 'AGENT'])
def data_science_dashboard_view(request):
    context = get_data_science_dashboard_data(request.user)
    return render(request, 'ai_engine/data_science_dashboard.html', context)