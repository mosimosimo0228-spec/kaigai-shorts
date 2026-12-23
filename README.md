# 海外ショート解説チャンネル 自動制作

| 時刻(日本) | 動くもの | すること |
|---|---|---|
| 4:00 | GitHub Actions `discover.yml` | 使ってよい海外動画を探し、候補8本と一覧画像を保存 |
| 7:00 | クラウドのClaude (`AGENT_PROMPT.md`) | 1本選んで台本を書き、push |
| その直後 | GitHub Actions `render.yml` | 字幕・ナレーション・効果音をつけて動画を書き出し |
| 9:00 | 自分のPC `src/backup_writer.py` + FreeLLMAPI | 今日の台本がまだ無い日（Claudeの使用制限など）だけ、代わりに書いて push |
| 続けて | クラウドのClaude + Metricool | 仕上がりを確認し、その日いちばん見られる時刻に予約 |

## 予備の台本係（FreeLLMAPI）
PC の電源が入っていて、FreeLLMAPI に Google のキーが登録されているときに動きます。鍵は環境変数 `FREELLMAPI_KEY` に入れ、ファイルやGitHubには書きません。
内容の送り先は Google のモデルだけです。文字数・時刻・出典を検査し、別の確認役も通らなければ、その日は作りません。投稿や予約はしません。
試すとき: `python src/backup_writer.py --dry-run --force`（push せず `work/` に保存） / 記録: `work/backup.log`

## 自分のPCで試す
    pip install -r requirements.txt
    python src/render.py scripts/sample-bear.json

元動画を取りに行くときは、環境変数 `BOT_CONTACT` に自分の連絡先URLが必要です（素材サイトの規定）。
VOICEVOX を起動しておくとその声に、なければ Windows の内蔵音声になります。

## 設定 (`config.json`)
`queries` 探すジャンル / `posts_per_day` 1日の本数 / `styles` 動画の型ごとの声（classic=暁記ミタマ、skit=四国めたん）

## 任意: 伸びている動画のリスト
YouTube Data API のキーを GitHub の Secrets に `YOUTUBE_API_KEY` として入れると、`data/watchlist.json` に
海外で伸びているショートが並びます。許可を取る相手を探すためのもので、自動では使いません（`docs/permission-message.md`）。

## 音
効果音10種は [OtoLogic](https://otologic.jp) の素材（CC BY 4.0、出典は `assets/sfx/CREDITS.md`）です。商用利用できますが、**クレジットが必須**なので、説明文に自動で入る「効果音: OtoLogic」の行は消さないでください。BGM4種は計算で作った自作です。
音量は `config.json` の `sfx_volume` と `bgm_volume`。好きな曲を使うときは `assets/bgm/comic.mp3` のように置くと差し替わります（商用利用できる曲だけ）。

## 動画の型と声
| 型 | 声 | 見本 |
|---|---|---|
| `classic` 解説型 | VOICEVOX:暁記ミタマ | `scripts/sample-bear.json` |
| `skit` コント型 | VOICEVOX:四国めたん | `scripts/skit-otter.json` |

規約: [暁記ミタマ](https://yogataritobari.studio.site/#rules)（個人の収益化動画は申請不要、**法人は要問い合わせ**） / [四国めたん](https://zunko.jp/con_ongen_kiyaku.html)
中傷・政治・特定の思想や団体に関する内容には使えない。説明文のクレジットは消さないこと。
声を変えるときは `config.json` の `styles` で `speaker` と `credit` をそろえて直す。食い違うと書き出しが止まる。
