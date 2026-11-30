# Kneekura Talk Bun Club

CapCutで立ち絵会話動画を作るためのローカル編集補助ツール（初版 v0.1）。

## できること
- キャラごとの閉じ口・開き口・半開き口（任意）、位置、拡大率、字幕色、VOICEVOX話者IDを登録。
- 台本一括入力（キャラ名: セリフ の形式）。
- セリフごとに音声を指定、またはローカルVOICEVOXから合成。音声長に合わせて字幕と口パクを配置。
- 登場・退場を個別に設定（なし、フェード、上下左右スライド、ズーム、ポップ）。秒数も指定可能。
- 口パク切替をまたいでアニメーションの進行を維持するキーフレーム方式。
- 非発言キャラを閉じ口で表示するオプション。無効なら発言キャラのみ。
- 背景素材（任意）、セリフ間隔、字幕サイズ、口パク感度、FPSを設定。
- CapCut草稿にキャラ別映像トラック・音声・字幕を出力。書き出した草稿を後から編集できる設計。
- JSONプロジェクト保存・読込、SRT/音声/タイムラインJSONだけの生成にも対応。

## Windowsでの導入
Python 3.11以上を推奨。PowerShellで以下を実行。

```powershell
git clone https://github.com/genkimorimori252525-oss/Kneekura-Talk-bun-club
cd Kneekura-Talk-bun-club
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe talkbun.py
```

WAV以外の音声を使用する場合はFFmpegをインストールしてPATHを通す。VOICEVOXを使う場合は先にエンジンを起動（http://127.0.0.1:50021）。話者IDは使用する音声に合わせて指定する。音声・画像の利用条件は各素材の規約に従う。

## 操作
1. CapCut PC版の草稿保存フォルダを確認し、画面で指定。既存草稿と重ならない新しい名前を付ける。
2. キャラクター一覧で初期サンプル（大阪・まどか）を編集するか、不要なサンプルを削除し、新規キャラを登録。同じ寸法・同じ位置の透過PNGを閉じ口/開き口として登録する。半開きは任意。画像は立ち絵全体を想定。
3. セリフを追加し、キャラ・セリフ・音声ファイル（空ならVOICEVOX）・登退場効果と秒数を選択する。
4. JSONを保存し、まず「素材・SRT生成」で音声と字幕を確認する。
5. CapCutを閉じて「CapCut草稿生成」を実行。CapCutを再起動し新規プロジェクトを確認する。草稿名重複の場合は上書きせずエラーになる。
6. CapCutでゲーム映像や演出を追加する。生成した素材と元の立ち絵は移動・削除しない。

## アニメーション設定
| 値 | 効果 |
|---|---|
| none | なし |
| fade | 透明度のフェードイン/アウト |
| left/right/up/down | 指定方向から入場/指定方向へ退場 |
| zoom | 縮小状態から拡大/縮小して退場 |
| pop | 弾むように拡大/縮小 |

セリフの長さより登場・退場の合計が長い場合、登場を優先して退場時間を短縮する。アニメーションは発言区間に適用する。退場したキャラは次に自身が発言するまで非表示を維持する。最初の発言に登場効果を指定したキャラは、それ以前は非表示になる。背景は音声の総尺まで（元の動画が短い場合は元の長さまで）配置。フェードは立ち絵に適用し、字幕・音声には適用しない。

## テスト / CLI
```powershell
.\.venv\Scripts\python.exe talkbun.py --selftest
.\.venv\Scripts\python.exe talkbun.py talkbun.json --plan-only
.\.venv\Scripts\python.exe talkbun.py talkbun.json
```

自己テストは合成WAVによる無音・発声判定、区間の連続性、フェードとSRT時刻を確認する。CapCut実機検証とは別。

## 制約・設計方針
- pyCapCutは非公式。CapCut PC版のバージョンにより草稿互換性が異なる。最新版を含む実機動作は未確認。スマホ版直接連携は対象外。
- CapCut本体を自動クリックしたり、既存草稿を書き換えたりしない。新規草稿のみ生成する。
- 口パクは短区間RMS・相対しきい値方式。母音や音素の認識ではない。
- 字幕は入力テキストを利用し、音声認識は行わない。独立編集できる字幕クリップとして生成。
- キャラクター演出は発言単位。表情差分・瞬き・セリフ途中の任意キーフレーム・複数効果の同時指定・視覚プレビュー・差分再生成は今後の拡張候補。
- VOICEVOXを使わず、既存音声ファイルだけで運用可能。外部AI APIは不要。
- 生成した音声・SRT・タイムラインはプロジェクトの隣の talkbun_output に一意のフォルダで保存。草稿生成に失敗しても素材は残る。

参考: [pyCapCut](https://github.com/GuanYixuan/pyCapCut), [VOICEVOX Engine](https://github.com/VOICEVOX/voicevox_engine), [FFmpeg](https://ffmpeg.org/).
