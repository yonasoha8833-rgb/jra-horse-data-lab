# スマートフォンから外部競馬データを仮取り込みする手順

この手順は、外部データを検査して独立した成果物にするだけです。JRA本番データ（`data/race_results.json` など）には追加・上書きしません。

## 対応形式

- UTF-8のJSON配列（JSONオブジェクトの配列）
- CSV（1行目は列名）。UTF-8 / UTF-8 BOM / CP932に対応
- 1ファイル5MB以下
- 必須項目：`source_id`、`source_url`（HTTPS）、`retrieved_at`（ISO-8601）、`license_status`、`date`、`track`、`race_number`、`horse_name`
- `license_status` は `approved` / `review_required` / `restricted` / `unknown`
- 任意項目：`horse_number`、`horse_registration_number`、`distance`、`individual_last3f`、`race_last3f`、`race_last4f`、`race_lap_times`（CSVではJSON配列形式）、`corner_positions`、`surface`、`going`、`race_class` など

CSVの列名は上記の内部項目名と完全一致させてください。見本は [`external-data-record-template.csv`](external-data-record-template.csv) です。空欄の任意項目は未設定として扱います。提供元ごとに異なる列名の自動推測・自動変換は行いません。

仮データの照合・品質レポートでは、レースラップ配列（4〜25区間）、レース上がり3F/4F、個別上がり3F、コーナー位置の各項目について、保存済みの値だけを数えます。ラップ配列の数値範囲も再確認し、不正値や欠損値を補完しません。これらはレコード件数であり、異なるレース数を意味するものではありません。

項目名を合わせただけで、netkeiba・JRA-VAN等の元データを自動変換できるわけではありません。JRA-VANのJV-Dataは固定長レコード仕様であり、公式FAQでもCSV出力は対応ソフトのテキストエクスポート機能を使う案内です。出力ソフトごとに列構成が異なるため、この見本形式への変換は別途必要です。提供元の正式な出力仕様を確認してから変換してください。利用条件が未確認のデータは `review_required` または `unknown` にしてください。

## Android / GitHubブラウザーでの操作

1. リポジトリの「Add file」→「Upload files」を開きます。
2. CSVまたはJSONを `data/external-staging-input/records.csv`（または `records.json`）としてアップロードし、専用ブランチにコミットします。
3. Actionsタブで「Validate external race data upload」を選びます。
4. 「Run workflow」で、アップロードしたJSONのパスを入力して実行します。
5. 完了した実行を開き、Artifactsから `external-race-staging-*.zip` をダウンロードします。中のJSONが検査済み仮データです。

ワークフローは、指定パスが `data/external-staging-input/` 配下のCSVまたはJSONであることを確認します。入力データを自動で本番へ取り込む処理はありません。

## 注意

- 登録番号や馬番、レース番号、個別上がり3Fを推測で補完しないでください。
- 1レースの全頭データや一致条件が不足する場合は、本番照合の対象外です。
- ライセンス状態が `approved` でも自動採用されません。人による利用条件・内容確認が必要です。
- GitHub Actionsの手動実行ボタンは、このワークフローが既定ブランチに入った後に表示されます。
