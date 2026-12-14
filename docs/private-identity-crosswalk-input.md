# 非公開クロスウォークファイルの読み込み

identity_crosswalk_input.py は、契約上許可された非公開環境に置いた対応表をCSVまたはJSONから読み込み、既存の識別子・証拠検証を全行に適用します。

## CSV形式

次の7列が必須です。列順は任意です。

~~~csv
horse_bloodline_number,horse_profile_id,horse_registration_number,verification_status,evidence_source_url,evidence_reference,verified_at
2020101234,pw01dud10-2023/107074-0E,2020-12345,verified,https://www.jra.go.jp/JRADB/accessU.html,公式個別馬記録で人手確認,2026-12-14T20:30:00+09:00
~~~

- CSVはUTF-8（BOMあり/なし）またはCP932、JSONはUTF-8を受け付けます。
- JSONはオブジェクト配列である必要があります。
- 未知列、重複列、列数不一致、必須列欠落、形式・証拠・日時の不備はエラーにします。
- review_required は形式検証を通過しても識別子を付与しません。
- 読み込み関数はファイルをアップロード・保存・送信しません。

## 使用例

~~~python
from identity_crosswalk_input import read_identity_crosswalk_input
from training_identity_crosswalk import apply_verified_identity_crosswalk

rows = read_identity_crosswalk_input("private-crosswalk.csv")
result = apply_verified_identity_crosswalk(private_training_staging, rows)
print(result["identity_crosswalk_audit"])
~~~

監査結果には件数だけを出力し、識別子や証拠本文をログ・GitHub Actions・Artifactsへ出力しないでください。実データをGitHubへ登録する用途ではありません。
