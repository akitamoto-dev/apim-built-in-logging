import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

GATEWAY_URL = os.environ["APIM_GATEWAY_URL"]
SUBSCRIPTION_KEY = os.environ["APIM_SUBSCRIPTION_KEY"]
INFERENCE_API_PATH = os.environ.get("INFERENCE_API_PATH", "inference")
API_VERSION = os.environ.get("INFERENCE_API_VERSION", "2025-03-01-preview")
MODEL_NAME = os.environ.get("MODEL_NAME", "gpt-4.1-mini")

# APIM のゲートウェイを Responses API のエンドポイントとして使う。
# サブスクリプションキーを api_key (Bearer) で送る。
client = OpenAI(
    base_url=f"{GATEWAY_URL}/{INFERENCE_API_PATH}/openai/",
    api_key=SUBSCRIPTION_KEY,
    default_query={"api-version": API_VERSION},
)

prompt = "Pythonのリスト内包表記を一文で説明して。"
response = client.responses.create(
    model=MODEL_NAME,
    instructions="あなたは簡潔に答えるアシスタントです。日本語で答えてください。",
    input=prompt,
)

print(f"prompt: {prompt}")
print(f"answer: {response.output_text}")
print(f"total_tokens: {response.usage.total_tokens}")
print("Azure Monitor への取り込みには数分かかります。少し待ってから Log Analytics で確認してください。")
