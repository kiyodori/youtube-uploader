# youtube-uploader

ギガファイル便からファイルをダウンロードして、YouTube にプライベート動画としてアップロードするパイプラインツール。

## 機能

- ギガファイル便 URL からファイルを自動ダウンロード (`/tmp` に保存)
- YouTube Data API v3 経由でプライベート動画としてアップロード
- 3つの動作モードをサポート: ダウンロード+アップロード / ダウンロードのみ / アップロードのみ
- 複数チャンネル対応 (エイリアスでチャンネルを切り替え)
- 結果を JSON で出力 (進捗・ログは stderr)

## 必要環境

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)
- Google Cloud Console で YouTube Data API v3 を有効化した OAuth 2.0 認証情報

## セットアップ

### 1. uv をインストール

```bash
brew install uv
```

以降、依存ライブラリは `uv run` 実行時に自動でインストールされる。

### 2. Google Cloud Console で API を有効化

1. [Google Cloud Console](https://console.cloud.google.com/) にアクセス
2. 新しいプロジェクトを作成
3. 左メニュー「APIとサービス」→「ライブラリ」→ **YouTube Data API v3** を検索して有効化

### 3. OAuth 同意画面を設定

1. 「APIとサービス」→「OAuth 同意画面」
2. User Type: **外部** を選択して作成
3. アプリ名・メールアドレスなど必須項目を入力して保存

### 4. テストユーザーを追加

OAuth 同意画面はデフォルト「テスト中」ステータスのため、自分のアカウントを明示的に追加する必要がある。

1. 「APIとサービス」→「OAuth 同意画面」
2. サイドバーの「**対象**」セクションを開く
3. 「テストユーザー」の「**+ ADD USERS**」をクリック
4. アップロードしたいチャンネルの Google アカウントのメールアドレスを追加して保存

> 「アプリを公開」にする必要はない。個人利用ではテストユーザー追加で十分。

### 5. OAuth 2.0 クライアント ID を作成

1. 「APIとサービス」→「認証情報」→「認証情報を作成」→「OAuth クライアント ID」
2. アプリケーションの種類: **デスクトップアプリ**
3. 作成後、「JSON をダウンロード」をクリック
4. ダウンロードしたファイルを `credentials.json` にリネームしてこのディレクトリに配置

> `credentials.json` は `.gitignore` で除外済み。リポジトリにコミットしないこと。

### 6. 環境変数を設定

```bash
export YOUTUBE_CREDENTIALS_PATH=/path/to/credentials.json
```

### 7. 初回認証 (チャンネルごとに実施)

初回実行時にブラウザが開くので、アップロードしたいチャンネルの Google アカウントでログインする。

```bash
# チャンネル "main" の初回認証
uv run main.py --upload-only --file /path/to/video.mp4 --channel main

# チャンネル "gaming" の初回認証 (別の Google アカウントでログイン)
uv run main.py --upload-only --file /path/to/video.mp4 --channel gaming
```

認証が完了すると `token_<alias>.json` が自動保存され、以降はブラウザ認証不要。

> `token_*.json` は `.gitignore` で除外済み。リポジトリにコミットしないこと。

#### ブランドアカウントを選択する場合

ブラウザが開いたら必ずアカウント選択画面が表示される。そこで**メールアドレスではなくチャンネル名（ブランドアカウント名）**を直接選ぶ。

チャンネル名が一覧に出ない場合は、メールアドレスを選んだ次の画面でブランドアカウントの選択肢が表示されることがある。

それでも出ない場合は、先にブラウザで YouTube を開いて右上のアイコンから対象のブランドアカウントに切り替えてから、再度スクリプトを実行する。

> ブランドアカウントの「オーナー」または「メインオーナー」権限が必要。「管理者（編集者）」として招待されているだけの場合は選択肢に出ない。

## 使い方

### ダウンロード + アップロード (デフォルト)

ギガファイル便から取得してそのまま YouTube にアップロードする。

```bash
uv run main.py --url <gigafile_url> --channel <channel_alias>
```

### ダウンロードのみ

YouTube アップロードをスキップし、ダウンロード結果を JSON で出力する。

```bash
uv run main.py --url <gigafile_url> --download-only
```

### アップロードのみ

ダウンロードをスキップし、ローカルのファイルを直接アップロードする。

```bash
uv run main.py --upload-only --file <path> --channel <channel_alias>
```

複数ファイルを指定する場合は `--file` を繰り返す:

```bash
uv run main.py --upload-only --file /tmp/a.mp4 --file /tmp/b.mov --channel <channel_alias>
```

## 引数

| 引数 | 説明 |
|------|------|
| `--url` | ギガファイル便 URL (例: `https://124.gigafile.nu/0607-xxx`) — `--upload-only` 以外で必須 |
| `--channel` | YouTube チャンネルエイリアス — `--download-only` 以外で必須 |
| `--download-only` | ダウンロードのみ実行、アップロードをスキップ |
| `--upload-only` | アップロードのみ実行、ダウンロードをスキップ |
| `--file` | アップロードするローカルファイルパス (`--upload-only` で必須、複数指定可) |

## チャンネルエイリアス

`--channel` はトークンファイル名に対応するユーザー定義の識別子。

```
--channel main    →  token_main.json
--channel gaming  →  token_gaming.json
```

エイリアスごとに初回だけブラウザ認証が発生し、以降はトークンを自動リフレッシュして再利用する。

## 出力フォーマット

すべての出力は JSON (stdout)。進捗ログは stderr に出力される。

### ダウンロード + アップロード 成功

```json
{
  "status": "success",
  "channel_alias": "main",
  "channel_title": "My Channel",
  "channel_id": "UCxxx",
  "uploaded": [
    {
      "video_id": "abc123",
      "url": "https://youtu.be/abc123",
      "title": "video",
      "source_file": "video.mov",
      "privacy": "private"
    }
  ]
}
```

### ダウンロードのみ 成功

```json
{
  "status": "success",
  "files": [
    {
      "path": "/tmp/video.mov",
      "filename": "video.mov",
      "size_bytes": 6734352
    }
  ]
}
```

### エラー

```json
{"status": "error", "code": "URL_EXPIRED", "message": "..."}
```

## エラーコード

| コード | 説明 |
|--------|------|
| `URL_INVALID` | gigafile.nu の URL ではない |
| `URL_EXPIRED` | URL の有効期限切れ、またはファイルが存在しない |
| `DOWNLOAD_FAILED` | ダウンロード中のネットワークエラー |
| `MISSING_URL` | `--url` が未指定 (`--upload-only` 以外のモード) |
| `MISSING_CHANNEL` | `--channel` が未指定 |
| `MISSING_FILE` | `--upload-only` 時に `--file` が未指定 |
| `INVALID_ARGS` | `--download-only` と `--upload-only` を同時に指定 |
| `AUTH_REQUIRED` | `credentials.json` が見つからない |
| `API_ERROR_403` | YouTube API のクォータ超過または権限不足 |
| `UNKNOWN_ERROR` | 予期しないエラー |

## 開発

```bash
# テスト実行
uv run --extra dev pytest tests/ -v --cov=main

# カバレッジ確認
uv run --extra dev pytest tests/test_main.py --cov=main --cov-report=term-missing
```

## ファイル構成

```
.
├── main.py        # エントリポイント、引数解析、モード分岐
├── download.py    # ギガファイル便ダウンロードロジック
├── upload.py      # YouTube OAuth 認証・アップロードロジック
├── tests/
│   └── test_main.py
└── pyproject.toml
```
