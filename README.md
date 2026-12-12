# セールカレンダーポチ

ネット通販（Amazon・楽天市場・Yahoo!ショッピング・ヨドバシ）の**大型セール・季節特集**と、**毎月のお得な日**（楽天の5と0のつく日、Yahoo!の5のつく日など）を、
**時刻まで含む期間つきで月間カレンダーに記録する**静的サイト（公開予定 https://sale.netaful.jp/ ）。トップの主役は今月のカレンダー。
Kindle固有のセールは電書ポチの担当なので扱わない。ポチシリーズ共通のデザインと運用の型は、キャンペーンポチ（https://campaign.netaful.jp/ ）を手本にしている。

**収集（巡回）スクリプトは無い。** 4プラットフォームとも、イベントは人（またはマル）が公式発表を確認して `data/events/` に足す。
サイトは「データ → 毎朝の再生成」だけで動く（再生成しないと、今日の位置・開催中/終了の表示が古くなるため、毎朝やる）。
pip依存なしのPython標準ライブラリだけ（Python 3.9 以上）。

サイトのアクセント色は赤紫 `#8E24AA`（ダークモード `#CE93D8`。2026-12-11、オーナーがモルに一任して決定。ポチシリーズの他サイトと、カレンダーのプラットフォーム4色のどれとも重ならない色）。アイコンは pochi-branding の共通デザイン。プラットフォーム色は仮のまま（`config.json` の `site_accent` / `site_accent_dark` / `platforms[].color` で差し替え）。
アイコンは未作成。`config.json` の `assets`（`logo` / `favicon` / `apple_touch_icon` / `ogp`）にファイル名を書き、画像を `docs/assets/` に置くと自動で参照される（置かれていなければ何も出さない）。

## 使い方

```bash
python3 scripts/validate.py                 # data/ を検証して警告を表示（--strict で警告があれば終了コード1）
python3 scripts/generate_site.py            # docs/ 一式を生成（日本時間の「今」で判定）
python3 -m unittest discover -s tests       # テスト。ネットワーク不要
# ローカル確認（時刻を固定。本番の data/・docs/ を汚さない）
python3 scripts/generate_site.py --now 2026-12-10T21:00+09:00 --data-dir /path/to/work/data --docs-dir /path/to/work/docs
python3 scripts/generate_site.py --today 2026-12-10     # その日の正午(JST)として扱う
```

## データの置き場

| 場所 | 内容 |
|---|---|
| `data/events/<id>.json` | 大型セール・季節特集（1イベント1ファイル）。人が公式発表を確認して足す。手順は `ADDING_AN_EVENT.md`。**初期データは空** |
| `data/recurring.json` | 定例のお得な日のルール（毎月何日・第何曜日か）。月ごとに日付へ展開してカレンダーに出す |
| `config.json` | サイト名・色・広告・GA4・プラットフォームの表示名と色・カレンダーの月数 など |
| `docs/` | 生成物（GitHub Pages が配信）。コミットする |
| `tests/fixtures/events/` | テスト用の架空イベント（実際のセール情報ではない）。`tests/fixtures/invalid/` は検証で除外されるはずの壊れた例 |

### イベント（`data/events/<id>.json`）

| 項目 | 中身 |
|---|---|
| `id` | `<platform>-<識別子>`（例 `rakuten-supersale-202612`）。ファイル名と一致。ページは `/events/<id>/` |
| `platform` | `amazon` / `rakuten` / `yahoo` / `yodobashi` |
| `title` | 公式のイベント名 |
| `kind` | `large`（大型セール）/ `seasonal`（季節特集）/ `regular`（定例） |
| `start_at` / `end_at` | JST の ISO 8601（`2026-12-04T20:00:00+09:00`）。終了が公式に無ければ `end_at` は `null`。`01:59` は 1:59 台まで開催中として扱う |
| `benefit` | 還元条件の骨格（還元率・上限・買いまわり条件）を事実だけ短く。任意 |
| `entry_required` | `true` / `false` / `null`（公式で確認できていなければ `null`。「公式ページでご確認ください」と表示） |
| `official_url` / `source_url` | 公式のイベント・特設ページ／裏取りに使った出典（プレスリリース等）。どちらも `https://` |
| `first_seen` / `last_seen` | 記録を始めた日／最後に公式で確認した日（`YYYY-MM-DD`。`last_seen` は省略可） |

**状態（開催中／近日開始／終了）は保存しない**。生成時の時刻（JST）から決める。記録しないもの: 対象商品の列挙・ポイント細則の全文・説明文の転記・画像。

### 検証（壊れたデータは止めずに除外）

`scripts/sale_common.py` の `validate_event` / `validate_rule`。生成時と `validate.py` の両方で同じ検証をし、問題があるファイルは**警告を出して除外**する（ビルドは失敗させない）。

| 検査 | 内容 |
|---|---|
| 必須項目 | id・platform・title・kind・start_at・official_url・source_url・first_seen |
| id | 半角小文字・数字・`-`・`_`、ファイル名と一致、`<platform>-` で始まる |
| platform / kind | 上の表の値だけ |
| 日時 | JST（`+09:00`）の ISO 8601 だけ。`Z`・オフセット無し・存在しない日時は不可 |
| 順序 | `start_at` <= `end_at` |
| URL | `https://` で始まる |
| entry_required | `true` / `false` / `null` |

### 定例のお得な日（`data/recurring.json`）

`rules[]` の各ルールは `id`・`platform`・`title`・`schedule`・`hours`・`benefit`・`benefit_as_of`・`entry_required`・`official_url`・`basis`・`verified_at`。
`schedule` の型は4つ。

```
{"type": "monthly_days", "days": [5, 15, 25]}                    毎月の日付（30日・31日が無い月は飛ばす）
{"type": "weekly", "weekday": "sun"}                              毎週の曜日
{"type": "nth_weekday", "weekday": "sun", "nth": [1, 3]}          毎月の第n曜日（-1 は最終）
{"type": "dates", "dates": ["2026-12-06", "2026-12-20"]}          発表された日付を手動で登録（Yahoo!のプレミアムな日曜日など）
```

`schedule` が `null` のルールはカレンダーに出さない（日程が確認できていないもの）。`basis` は根拠（資料のどこか。サイトには出さない）、
`verified_at` は公式ページで再確認した日（空なら未確認）。**資料で確認できない項目は空のまま**にする。現在のルールと根拠は `data/recurring.json` を参照。

## 表示（`docs/`）

- `/` トップ: 今月の月間カレンダー（広い画面は週ごとのグリッド＋大型セールの期間の帯＋定例日の札。狭い画面（720px以下）も7列のマス目で、日付とプラットフォーム色の小さな印（`config.json` の `platforms[].mark` の1字。3種類を超えると「ほか n件」）を出し、マスを選ぶと下の詳細パネルがその日に切り替わる。初期表示は今日。JS無しでも初期の日は静的に出る）、今日から7日間のお得な日、開催中（終了が近い順・「あと何日」）、近日開始、検索
- `/calendar/` と `/calendar/YYYY-MM/`: 月別カレンダー（今月の前2か月〜後6か月。`calendar_months_back` / `_forward`）。今月のページは canonical がトップ・sitemap に載せない
- `/platforms/` と `/platforms/<slug>/`: プラットフォーム別（開催中・近日開始・毎月のお得な日・終了）
- `/events/<id>/`: 個別ページ（事実表: 期間・いつまで・あと何日・還元条件の骨格・エントリー要否・公式リンク・出典）
- `/daily/`: 毎月のお得な日の一覧（開催日・還元の骨格・エントリー・次回の日付）
- `/year/`: 年間の見通し（登録済みの大型セール・季節特集を開始月ごとに。定例は含めない）
- `search-index.json`・`sitemap.xml`・`robots.txt`（AI学習用クローラは拒否）・`feed.json`（ポチフル連携。新しく記録した開催中・近日開始のイベント、source は `sale`）・`CNAME`（sale.netaful.jp）
- 日時の判定はすべてJST。終了が翌日1:59のような日またぎも帯に出る（`end_at` が 23:59 なら翌日には伸びない）。終了日未定のイベントの帯は、開始日から今日まで
- 広告は他ポチと共用のAdSense（`config.json`）、フッターの開示文は広告あり版、GA4は `ga_measurement_id` が空の間はタグを出さない

## 運用

- `.github/workflows/update.yml` は `workflow_dispatch` のみ（scheduleもpushトリガーも無い）。**Cloud Scheduler から起動**する（ジョブ名の想定 `sale-pochi-update`、毎朝1回。時刻は運営者が決める）。
  手順は 検証 → 生成 → 除外データの通知 → コミット・push（衝突対策・コンフリクトマーカー検査つき）→ 失敗通知（NTFY）。`NTFY_TOPIC` は GitHub Secrets。新着通知は無い。
  検証で除外されたデータ（壊れたイベント・ルール）があると、生成は続けたうえで NTFY に除外件数とファイル名だけ通知する（直るまで毎朝届く。`NTFY_PAUSED` で止まる）。
- `.github/workflows/test.yml` は PR と main への push で、ネットワークを使わない `python3 -m unittest discover -s tests` と `python3 scripts/validate.py --strict` を回す（secrets 不使用）。マージ前に、検証の警告（＝本番では黙って除外されるデータ）に気づける。
- イベントの追加は、ブランチ → PR → 所有者の確認後にマージ（`ADDING_AN_EVENT.md`）。`docs/` はマージ後の毎朝の再生成（または手元の生成）で更新される。
- 定例ルール・設定（`data/recurring.json`・`config.json`）の変更は所有者の確認後。

## Pages の設定

GitHub Pages: Source は **main ブランチの `/docs`**。カスタムドメイン `sale.netaful.jp`（`docs/CNAME` は生成物）。DNS・HTTPS は所有者が設定する。

## 公開までに必要なこと（未実施・所有者の確認後）

1. GA4プロパティの発行と `config.json` の `ga_measurement_id`、Search Console 登録。
2. GitHub Pages・DNS（sale.netaful.jp）・Cloud Scheduler のジョブ作成、リポジトリ Secrets（`NTFY_TOPIC`）。
3. ポチフル連携: `sites.json`・各サイトのフッター・ローテーターの3か所セット。ポチフルの feed 仕様の source キーに `sale` を追加する。
4. アイコン（`docs/assets/` の画像と `config.json` の `assets`）、アクセント色・プラットフォーム色の確定。
5. `data/recurring.json` の `verified_at`（公式ページでの再確認）。プレミアムな日曜日の開催日の確認。

## 既知の限界

- 大型イベントの初期データは空。公式発表を確認して足すまで、カレンダーには定例のお得な日だけが出る。
- 定例ルールの値（還元率・上限）は2026年12月時点の資料に基づく（一部は第三者まとめ）。変更に自動では追従しない。
- 生成は1日1回（朝）なので、一覧の区分け（開催中／近日開始の節）・カレンダーの帯・今日の位置は生成時点のまま。状態ラベルと「あと何日／開始まで」だけ、閲覧時にブラウザのJSが現在時刻（JST）で補正する（HTMLの `data-sale-start` / `data-sale-end` を読む。判定規則は `sale_common.status_of` と同じ。JSが動かなければ生成時点の静的表示のまま）。
- 終了日未定のイベントは、カレンダーの帯が「開始日〜今日」になる（未来には伸ばさない）。
- 年間の見通しは、登録済みのものだけ。Amazonの年間スケジュール等の予測は載せない（公式発表の確認が前提）。
