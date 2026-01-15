import instructor
from openai import OpenAI
from app.core.config import settings

# Initialize OpenAI client
openai_client = OpenAI(api_key=settings.openai_api_key)

# Patch client with instructor for structured outputs
llm_client = instructor.patch(openai_client)

