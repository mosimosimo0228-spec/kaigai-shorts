# 海外ショート解説チャンネル 自動制作

| 時刻(日本) | 動くもの | すること |
|---|---|---|
| 4:00 | GitHub Actions `discover.yml` | 使ってよい海外動画を探し、候補8本と一覧画像を保存 |
| 7:00 | クラウドのClaude (`AGENT_PROMPT.md`) | 1本選んで台本を書き、push |
| その直後 | GitHub Actions `render.yml` | 字幕・ナレーション・効果音をつけて動画を書き出し |
| 続けて | クラウドのClaude + Metricool | 仕上がりを確認し、その日いちばん見られる時刻に予約 |

## 自分のPCで試す
    pip install -r requirements.txt
    python src/render.py scripts/sample-bear.json

元動画を取りに行くときは、環境変数 `BOT_CONTACT` に自分の連絡先URLが必要です（素材サイトの規定）。
VOICEVOX を起動しておくとその声に、なければ Windows の内蔵音声になります。

## 設定 (`config.json`)
`queries` 探すジャンル / `posts_per_day` 1日の本数 / `voicevox_speaker` 声の番号（変えたら `voicevox_credit` も必ず変更）

## 任意: 伸びている動画のリスト
YouTube Data API のキーを GitHub の Secrets に `YOUTUBE_API_KEY` として入れると、`data/watchlist.json` に
海外で伸びているショートが並びます。許可を取る相手を探すためのもので、自動では使いません（`docs/permission-message.md`）。

## 音
効果音15種とBGM4種は計算で作った自作音なので、著作権の申し立てを受けません。
音量は `config.json` の `sfx_volume` と `bgm_volume`。好きな曲を使うときは `assets/bgm/comic.mp3` のように置くと差し替わります（商用利用できる曲だけ）。

## 声
VOICEVOX:暁記ミタマ（番号122）。[キャラクター規約](https://yogataritobari.studio.site/#rules)では、個人が収益化した動画に使うのは「非商用」扱いで申請不要。
**法人で運営する場合は事前の問い合わせが必要。** 中傷・政治・特定の思想や団体に関する内容には使えない。説明文のクレジットは消さないこと。
声を変えるときは `python src/audition.py 190` で聞き比べ用の音声を作り、`voicevox_speaker` と `voicevox_credit` をそろえて直す。食い違うと書き出しが止まる。
