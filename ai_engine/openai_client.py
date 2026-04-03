from openai import OpenAI
from django.conf import settings


def get_openai_client():
    return OpenAI(
        api_key=settings.OPENAI_API_KEY,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
    )