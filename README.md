# APIM の組み込みロギングによる LLM のトークン・プロンプト・応答の記録

Azure API Management（APIM）の組み込み LLM ロギングで、ゲートウェイを通過した LLM リクエストの消費トークン・プロンプト・応答を、アプリ側に追加実装することなく Azure Monitor（Log Analytics）へ自動収集し、Azure ポータルの Log Analytics で確認する構成の検証

元ネタは [AI-Gateway リポジトリの built-in-logging ラボ](https://github.com/Azure-Samples/AI-Gateway/tree/main/labs/built-in-logging)。

## ファイル

| ファイル | 役割 |
| --- | --- |
| `main.bicep` / `params.json` | インフラ定義とパラメータ |
| `policy.xml` | APIM の API ポリシー（バックエンド指定のみ） |
| `deploy.sh` / `cleanup.sh` | デプロイ・クリーンアップ |
| `01-generate-traffic.py` | ゲートウェイ経由で 1 リクエスト送信 |
| `02-query-logs.py` | KQL クエリでログを取得（ポータル確認と同じログ） |
| `requirements.txt` | Python の依存パッケージ |

## 構成

- Log Analytics Workspace（ログの保存先）
- APIM（Basicv2、システム割り当てマネージド ID）。Azure Monitor 診断設定（azuremonitor ロガー = Log Analytics）を構成
- 単一リージョンの Microsoft Foundry アカウントと `gpt-4.1-mini` デプロイ
  - foundry1: Japan East
- APIM 上の Inference API。診断設定で **LLM ロギング**（トークン・プロンプト・応答本文の記録）を有効化
- Foundry への `Cognitive Services OpenAI User` ロール割り当て（APIM → Foundry はキーレス）

クライアントは APIM のサブスクリプションキー（`api-key` ヘッダー）で認証し、APIM はマネージド ID で Foundry を呼び出す。ゲートウェイの診断ロギングがリクエスト/応答のメタデータと本文を Azure Monitor へ送信し、`ApiManagementGatewayLlmLog` / `ApiManagementGatewayLogs` テーブルへ蓄積される。

## 前提

- Azure CLI（`az`）でログイン済み、対象サブスクリプションを選択済み
- `gpt-4.1-mini`（GlobalStandard）のクォータ
- [uv](https://docs.astral.sh/uv/)（Python 実行）

## デプロイ

`deploy.sh` を実行すると、次の手順が自動で進む。再実行可能。

1. デプロイされるリソースの差分を事前表示（`az deployment group what-if`）
2. Bicep（`main.bicep` + `params.json`）をデプロイ
3. ゲートウェイ URL・サブスクリプションキー・Log Analytics ワークスペース ID を `.env` に書き出し（検証コードが読み込む）

```bash
./deploy.sh
```

ログはポリシーではなく Inference API の診断設定（Diagnostic Logs > Azure Monitor）で有効化する。本検証ではプロンプト・応答の**本文まで記録**する設定とし、機微情報がログに乗ることを確認する。

## 検証の実行

`uv` が [requirements.txt](./requirements.txt) の依存を解決して実行する。事前のインストールは不要。

```bash
# APIM 経由で 1 リクエスト送る
uv run --with-requirements requirements.txt 01-generate-traffic.py

# (Azure Monitor への取り込みラグを数分待つ)

# KQL でトークン・プロンプト・応答を取得する
uv run --with-requirements requirements.txt 02-query-logs.py
```

ログの確認は Azure ポータルの Log Analytics で `ApiManagementGatewayLlmLog` を開いて行う。`02-query-logs.py` は、同じログを KQL クエリ（`az monitor log-analytics query`）で取得するスクリプト。トラフィック生成（`01`）とログ取得（`02`）の間には Azure Monitor の取り込みラグ（数分）がある。空を返す場合は、少し待ってから再実行する。

## クリーンアップ

リソースグループの削除に加え、ソフトデリート対象（Microsoft Foundry / Cognitive Services・API Management）のパージまで行う。

```bash
./cleanup.sh
```
