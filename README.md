# youtube-uploader

YouTube Data API v3 を使って動画を非公開でアップロードする OpenClaw Skill。

依存ライブラリの管理に [uv](https://docs.astral.sh/uv/) を使用。venv の手動操作は不要。

## `--channel` について

`--channel` はユーザーが任意につけるチャンネルの**エイリアス**です。YouTube API 上のチャンネル名やチャンネルIDではありません。

エイリアスごとにトークンファイルが作られ、複数チャンネルを切り替えられます。

```bash
uv run upload.py --file video.mp4 --channel main    # → token_main.json を使用
uv run upload.py --file video.mp4 --channel gaming  # → token_gaming.json を使用
```

アップロード前に API から実際のチャンネル名・チャンネルIDを取得して stderr に表示します。

## ファイル構成

```
youtube-uploader/
├── SKILL.md               # OpenClaw skill 定義
├── upload.py              # アップロードスクリプト (PEP 723 インライン依存)
├── requirements.txt       # 参照用 (uv が自動管理するため手動インストール不要)
├── .gitignore
├── credentials.json       # 要配置 (Google Cloud Console からダウンロード)
├── token_main.json        # エイリアス "main" の認証トークン (自動生成)
└── token_gaming.json      # エイリアス "gaming" の認証トークン (自動生成)
```

## セットアップ

### 1. uv をインストール (両方の Mac で実施)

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
4. ダウンロードしたファイルを `credentials.json` にリネームして本ディレクトリに配置

> credentials.json は `.gitignore` で除外済み。リポジトリにコミットしないこと。

### 6. OpenClaw Skill として登録 (Mac mini)

```bash
cp -r youtube-uploader ~/.openclaw/skills/youtube-uploader
```

### 7. 初回認証 (チャンネルごと・両方の Mac で実施)

初回実行時にブラウザが開くので、アップロードしたいチャンネルの Google アカウントでログインする。

```bash
# チャンネル "main" の初回認証
uv run upload.py --file /path/to/video.mp4 --channel main

# チャンネル "gaming" の初回認証 (別のGoogleアカウントでログイン)
uv run upload.py --file /path/to/video.mp4 --channel gaming
```

認証が完了すると `token_<alias>.json` が自動保存され、以降はブラウザ認証不要。

> token_*.json は `.gitignore` で除外済み。リポジトリにコミットしないこと。

#### ブランドアカウントを選択する場合

ブラウザが開いたら必ずアカウント選択画面が表示される。そこで**メールアドレスではなくチャンネル名（ブランドアカウント名）**を直接選ぶ。

チャンネル名が一覧に出ない場合は、メールアドレスを選んだ次の画面でブランドアカウントの選択肢が表示されることがある。

それでも出ない場合は、先にブラウザで YouTube を開いて右上のアイコンから対象のブランドアカウントに切り替えてから、再度スクリプトを実行する。

> ブランドアカウントの「オーナー」または「メインオーナー」権限が必要。「管理者（編集者）」として招待されているだけの場合は選択肢に出ない。

## 使い方

```bash
uv run upload.py --file <動画ファイルのパス> --channel <チャンネル名>
```

### 引数

| 引数 | 必須 | 説明 |
|------|------|------|
| `--file` | はい | アップロードする動画ファイルの絶対パス |
| `--channel` | はい | チャンネルエイリアス (例: `main`, `gaming`)。token ファイルの選択に使用 |

### 出力

アップロード進捗は stderr に表示される。完了後、結果が JSON として stdout に出力される。

**成功時**
```json
{"status": "success", "video_id": "abc123xyz", "url": "https://youtu.be/abc123xyz", "title": "my_video", "channel_alias": "main", "channel_title": "My YouTube Channel", "channel_id": "UCxxxxxxxxxxxxxx", "privacy": "private"}
```

**失敗時**
```json
{"status": "error", "code": "FILE_NOT_FOUND", "message": "Video file not found: /path/to/video.mp4"}
```

### エラーコード

| コード | 原因 |
|--------|------|
| `FILE_NOT_FOUND` | 指定した動画ファイルが存在しない |
| `AUTH_REQUIRED` | `credentials.json` が見つからない |
| `API_ERROR_403` | API クォータ超過または権限不足 |
| `API_ERROR_400` | リクエスト不正 (ファイル形式を確認) |
| `UNKNOWN_ERROR` | 予期しないエラー (message を確認) |

## テスト

```bash
uv run --extra dev pytest tests/ -v --cov=upload --cov-report=term-missing
```

## 仕様

- プライバシー設定は **非公開 (private)** 固定
- 動画タイトルはファイル名から自動生成 (拡張子除く)
- 説明文は空
- resumable upload 対応 (1 MB チャンク、大容量ファイル可)
