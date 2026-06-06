import json
import os
import subprocess

from dotenv import load_dotenv

load_dotenv()

WORKSPACE_ID = os.environ["LOG_ANALYTICS_WORKSPACE_ID"]

# ApiManagementGatewayLlmLog は 1 リクエストが CorrelationId を共有する複数行に分かれて記録される
# (リクエスト本文の行・応答本文の行・トークン数の行)。CorrelationId 単位で集約して 1 件に束ねる。

# 1. サブスクリプション × デプロイ × モデル別の累計トークン
# サブスクリプション ID は LLM ログに無いため、CorrelationId で ApiManagementGatewayLogs と join して補う。
AGGREGATE_QUERY = """
ApiManagementGatewayLlmLog
| where TimeGenerated > ago(1h)
| summarize
    TotalTokens = max(toint(TotalTokens)),
    DeploymentName = take_anyif(DeploymentName, isnotempty(DeploymentName)),
    ModelName = take_anyif(ModelName, isnotempty(ModelName))
    by CorrelationId
| join kind=leftouter (
    ApiManagementGatewayLogs
    | where TimeGenerated > ago(1h)
    | summarize SubscriptionId = take_any(ApimSubscriptionId) by CorrelationId
  ) on CorrelationId
| summarize SumTotalTokens = sum(TotalTokens), Requests = count()
    by SubscriptionId, DeploymentName, ModelName
""".strip()

# 2. リクエストごとのプロンプトと応答本文
# Responses API のログは RequestMessages={instructions, input}、
# ResponseMessages=[{content:[{type:"output_text", text}], ...}] の構造。
MESSAGES_QUERY = """
ApiManagementGatewayLlmLog
| where TimeGenerated > ago(1h)
| summarize
    RequestMessages = take_anyif(RequestMessages, RequestMessages != "None" and isnotempty(RequestMessages)),
    ResponseMessages = take_anyif(ResponseMessages, ResponseMessages != "None" and isnotempty(ResponseMessages)),
    ModelName = take_anyif(ModelName, isnotempty(ModelName)),
    DeploymentName = take_anyif(DeploymentName, isnotempty(DeploymentName)),
    TotalTokens = max(toint(TotalTokens)),
    TimeGenerated = max(TimeGenerated)
    by CorrelationId
| extend Input = tostring(parse_json(RequestMessages).input)
| extend Output = tostring(parse_json(ResponseMessages)[0].content[0].text)
| where TotalTokens > 0 and isnotempty(Output)
| project CorrelationId, Input, Output, ModelName, DeploymentName, TotalTokens, TimeGenerated
| sort by TimeGenerated asc
""".strip()


def run_query(query: str) -> list[dict]:
    result = subprocess.run(
        [
            "az", "monitor", "log-analytics", "query",
            "--workspace", WORKSPACE_ID,
            "--analytics-query", query,
            "--output", "json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


print("==> 集計クエリ (サブスクリプション × デプロイ × モデル別の累計トークン)")
aggregate = run_query(AGGREGATE_QUERY)
for row in aggregate:
    print(f"  sub={row.get('SubscriptionId')} / deploy={row.get('DeploymentName')} "
          f"/ model={row.get('ModelName')} / tokens={row.get('SumTotalTokens')} "
          f"/ requests={row.get('Requests')}")

print("\n==> 本文クエリ (リクエストごとのプロンプトと応答)")
messages = run_query(MESSAGES_QUERY)
for row in messages:
    print(f"  tokens={row.get('TotalTokens')} / in={str(row.get('Input'))[:30]} "
          f"/ out={str(row.get('Output'))[:30]}")

with open("result-logs.json", "w", encoding="utf-8") as f:
    json.dump({"aggregate": aggregate, "messages": messages}, f, ensure_ascii=False, indent=2)

print(f"\n保存しました: result-logs.json (集計 {len(aggregate)} 件 / 本文 {len(messages)} 件)")
if not aggregate and not messages:
    print("ログが空の場合は、Azure Monitor への取り込みラグの可能性があります。数分待って再実行してください。")
