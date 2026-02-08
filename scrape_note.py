import requests
import re
import sys
import time
import getpass
from markdownify import markdownify as md
from pathlib import Path

LOGIN_URL = "https://note.com/api/v1/sessions/sign_in"
LIST_URL = "https://note.com/api/v2/creators/{username}/contents?kind=note&page={page}"
ARTICLE_URL = "https://note.com/api/v3/notes/{key}"


def create_session(email: str, password: str) -> requests.Session:
    """note.comにログインしてセッションを返す"""
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Content-Type": "application/json",
    })

    print("[ログイン] 認証中...")
    resp = session.post(LOGIN_URL, json={"login": email, "password": password}, timeout=30)

    if resp.status_code != 201:
        print(f"  ログイン失敗 (HTTP {resp.status_code})")
        sys.exit(1)

    data = resp.json()
    if "error" in data:
        print(f"  ログイン失敗: {data['error'].get('message', '不明なエラー')}")
        sys.exit(1)

    print("  ログイン成功!\n")
    return session


def sanitize_filename(name: str) -> str:
    """ファイル名に使えない文字を置換する"""
    name = re.sub(r'[\\/:*?"<>|]', '_', name)
    name = name.strip('. ')
    if len(name) > 200:
        name = name[:200]
    return name


def fetch_article_list(session: requests.Session, username: str) -> list[dict]:
    """ユーザーの全記事一覧をAPIから取得する"""
    articles = []
    page = 1
    while True:
        url = LIST_URL.format(username=username, page=page)
        print(f"  記事一覧を取得中... (ページ {page})")
        resp = session.get(url, timeout=30)
        resp.raise_for_status()
        data = resp.json()["data"]

        for item in data["contents"]:
            articles.append({
                "title": item["name"],
                "key": item["key"],
                "url": item["noteUrl"],
                "published_at": item.get("publishAt", ""),
            })

        if data["isLastPage"]:
            break
        page += 1
        time.sleep(1)

    return articles


def fetch_article_body(session: requests.Session, key: str) -> str:
    """個別記事の本文HTMLをAPI v3から取得する"""
    url = ARTICLE_URL.format(key=key)
    resp = session.get(url, timeout=30)
    resp.raise_for_status()
    body_html = resp.json()["data"]["body"]
    return body_html or ""


def html_to_markdown(html: str) -> str:
    """HTMLをMarkdownに変換する"""
    return md(html, heading_style="ATX", strip=["img"]).strip()


def scrape_note(session: requests.Session, username: str, base_dir: str = "./articles"):
    """メイン処理: 記事一覧取得 → 各記事の本文取得 → MD保存"""
    out = Path(base_dir) / username
    out.mkdir(parents=True, exist_ok=True)

    print(f"[1/3] {username} の記事一覧を取得します...")
    articles = fetch_article_list(session, username)
    print(f"  → {len(articles)} 件の記事が見つかりました\n")

    if not articles:
        print("記事が見つかりませんでした。")
        return

    print("[2/3] 各記事の本文を取得してMarkdownに変換します...")
    for i, article in enumerate(articles, 1):
        title = article["title"]
        key = article["key"]
        print(f"  ({i}/{len(articles)}) {title}")

        try:
            body_html = fetch_article_body(session, key)
            body_md = html_to_markdown(body_html)
        except Exception as e:
            print(f"    ⚠ 本文の取得に失敗しました: {e}")
            body_md = "(取得失敗)"

        content = f"# {title}\n\n"
        if article["published_at"]:
            content += f"> 公開日: {article['published_at'][:10]}  \n"
            content += f"> 元URL: {article['url']}\n\n"
        content += "---\n\n"
        content += body_md + "\n"

        filename = sanitize_filename(title) + ".md"
        filepath = out / filename
        filepath.write_text(content, encoding="utf-8")
        print(f"    → {filename}")

        time.sleep(1)

    print(f"\n[3/3] 完了! {len(articles)} 件の記事を {out.resolve()} に保存しました。")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使い方: python scrape_note.py <ユーザー名> [出力ディレクトリ]")
        print("例:     python scrape_note.py celeron_tape ./articles")
        sys.exit(1)

    username = sys.argv[1]
    base_dir = sys.argv[2] if len(sys.argv) >= 3 else "./articles"

    email = input("note.com メールアドレス: ")
    password = getpass.getpass("パスワード: ")

    session = create_session(email, password)
    scrape_note(session, username, base_dir)
