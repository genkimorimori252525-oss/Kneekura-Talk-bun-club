# YMM4版

## A. まず標準機能を試す（プラグイン不要）
公式配布: https://manjubox.net/ymm4/
キャラ名をYMM4側にも同名で登録し、Talk Bun Clubで「YMM4台本」を押す。
YMM4の「ツール → 台本読み込み」でCSVを開きタイムラインに追加。
立ち絵・口パク・音声・字幕・表情・エフェクトはYMM4のネイティブ設定を利用する。
CSVに独自の表情、録音WAV、フェード設定は渡らない。
公式仕様: https://manjubox.net/ymm4/faq/editing/台本ファイルをもとにボイスアイテムを追加する/

## B. Talk Bun Clubの設定を持ち込む（オプション）
「YMM4連携パック」を押す。WAV、SRT、透過PNG、EditPlan JSONが生成される。
表情差分と口パク、立ち位置、フェード・移動・ズーム・ポップは、同じタイミング計算を使って透過PNGクリップへ変換する。音声・字幕は別アイテム。字幕書式はYMM4で設定する。
アニメーションはキーフレームではなくPNGのフレーム区間として配置されるため、変更するときはTalk Bun Clubで再生成する。長い台本はプランが複数に分割される。

非公式プラグイン: https://github.com/SCPgamerscp/ymm4MCP
公式機能だけで足りる場合は不要。導入する場合は上流の説明に従ってYMM4プラグインとサーバーをインストールし、YMM4内でサーバーを起動。
新規プロジェクトを作って保存し、解像度・FPSをTalk Bun Clubに合わせる。
Talk Bun Clubの仮想環境にオプション依存を入れる。

```powershell
.\.venv\Scripts\python.exe -m pip install mcp
.\.venv\Scripts\python.exe ymm4\apply_bundle.py "C:\path\to\bundle" --server "C:\path\to\mcp-server\server.py"
# 計画が合格した場合のみ、実際に配置（確認プロンプトあり）
.\.venv\Scripts\python.exe ymm4\apply_bundle.py "C:\path\to\bundle" --server "C:\path\to\mcp-server\server.py" --apply
```
サーバー用Pythonが既定場所と違う場合は --python を指定する。接続トークンはリポジトリに保存しない。
本連携はYMM4/プラグインの実機未検証。PNGの表示サイズ・配置・字幕・読み込み時間を短いサンプルで確認してから使うこと。
