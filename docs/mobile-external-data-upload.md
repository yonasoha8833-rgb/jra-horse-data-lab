# スマートフォンから外部競馬データを仮取り込みする手順

この手順は、外部データを検査して独立した成果物にするだけです。JRA本番データ（`data/race_results.json` など）には追加・上書きしません。

## 対応形式

- UTF-8のJSON配列（JSONオブジェクトの配列）
- 1ファイル5MB以下
- 必須項目：`source_id`、`source_url`（HTTPS）、`retrieved_at`（ISO-8601）、`license_status`、`date`、`track`、`race_number`、`horse_name`
- `license_status` は `approved` / `review_required` / `restricted` / `unknown`
- 任意項目：`horse_number`、`horse_registration_number`、`distance`、`individual_last3f` など

項目名を合わせただけで、netkeiba・JRA-VAN等の元データを自動変換できるわけではありません。提供元の正式な出力仕様を確認してから変換してください。利用条件が未確認のデータは `review_required` または `unknown` にしてください。

## Android / GitHubブラウザーでの操作

1. リポジトリの「Add file」→「Upload files」を開きます。
2. 変換済みJSONを `data/external-staging-input/records.json` としてアップロードし、専用ブランチにコミットします。
3. Actionsタブで「Validate external race data upload」を選びます。
4. 「Run workflow」で、アップロードしたJSONのパスを入力して実行します。
5. 完了した実行を開き、Artifactsから `external-race-staging-*.zip` をダウンロードします。中のJSONが検査済み仮データです。

ワークフローは、指定パスが `data/external-staging-input/` 配下のJSONであることを確認します。入力データを自動で本番へ取り込む処理はありません。

## 注意

- 登録番号や馬番、レース番号、個別上がり3Fを推測で補完しないでください。
- 1レースの全頭データや一致条件が不足する場合は、本番照合の対象外です。
- ライセンス状態が `approved` でも自動採用されません。人による利用条件・内容確認が必要です。
- GitHub Actionsの手動実行ボタンは、このワークフローが既定ブランチに入った後に表示されます。
