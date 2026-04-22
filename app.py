from fastapi import FastAPI, Request, Response
import requests
import os
import json
import re
import html

app = FastAPI()

# Render 환경변수
NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET")


@app.get("/")
def root():
    return {"message": "네이버 검색 MCP 서버가 실행 중입니다."}


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\n", " ").replace("\r", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def call_naver_api(url: str, query: str, display: int = 3, sort: str = "sim"):
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET
    }

    params = {
        "query": query,
        "display": display,
        "sort": sort
    }

    response = requests.get(url, headers=headers, params=params)
    response.encoding = "utf-8"

    if response.status_code != 200:
        return {
            "error": "네이버 API 호출 실패",
            "status_code": response.status_code,
            "detail": response.text
        }

    return response.json()


@app.get("/search/news")
def search_news(query: str):
    url = "https://openapi.naver.com/v1/search/news.json"
    data = call_naver_api(url, query, display=3, sort="sim")

    if "error" in data:
        return data

    results = []
    for item in data.get("items", []):
        results.append({
            "title": clean_text(item.get("title")),
            "description": clean_text(item.get("description")),
            "link": item.get("link")
        })

    return {
        "query": query,
        "results": results
    }


@app.get("/search/blog")
def search_blog(query: str):
    url = "https://openapi.naver.com/v1/search/blog.json"
    data = call_naver_api(url, query, display=5, sort="sim")

    if "error" in data:
        return data

    results = []
    for item in data.get("items", []):
        results.append({
            "title": clean_text(item.get("title")),
            "description": clean_text(item.get("description")),
            "link": item.get("link"),
            "blogger_name": item.get("bloggername"),
            "post_date": item.get("postdate")
        })

    return {
        "query": query,
        "results": results
    }


@app.get("/summarize/blog")
def summarize_blog(query: str):
    blog_data = search_blog(query)

    if "error" in blog_data:
        return blog_data

    results = blog_data.get("results", [])

    if not results:
        return {
            "query": query,
            "summary": "검색 결과가 없습니다.",
            "results": []
        }

    summary_lines = []
    for i, item in enumerate(results[:3], start=1):
        title = item.get("title", "")
        desc = item.get("description", "")
        summary_lines.append(f"{i}. {title} - {desc}")

    summary_text = " / ".join(summary_lines)

    return {
        "query": query,
        "summary": f"'{query}'에 대한 네이버 블로그 검색 결과를 요약하면, {summary_text}",
        "results": results[:3]
    }


@app.post("/mcp")
async def mcp_endpoint(request: Request):
    body = await request.json()

    req_id = body.get("id")
    method = body.get("method")
    params = body.get("params", {})

    def success(result):
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": result
        }

    def error(code, message, data=None):
        payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {
                "code": code,
                "message": message
            }
        }
        if data is not None:
            payload["error"]["data"] = data
        return payload

    # notification은 응답 본문 없이 종료
    if isinstance(method, str) and method.startswith("notifications/"):
        return Response(status_code=204)

    # initialize
    if method == "initialize":
        return success({
            "protocolVersion": "2025-03-26",
            "capabilities": {
                "tools": {}
            },
            "serverInfo": {
                "name": "naver-mcp",
                "version": "1.1.0"
            }
        })

    # 도구 목록
    if method == "tools/list":
        return success({
            "tools": [
                {
                    "name": "search_naver_news",
                    "description": "Search Naver news by keyword",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Search keyword"
                            }
                        },
                        "required": ["query"]
                    }
                },
                {
                    "name": "search_naver_blog",
                    "description": "Search Naver blog posts by keyword",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Search keyword"
                            }
                        },
                        "required": ["query"]
                    }
                },
                {
                    "name": "summarize_naver_blog",
                    "description": "Summarize Naver blog search results by keyword",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Keyword for blog summary"
                            }
                        },
                        "required": ["query"]
                    }
                }
            ]
        })

    # 도구 실행
    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments", {})

        if tool_name == "search_naver_news":
            query = arguments.get("query", "")
            result = search_news(query)
            return success({
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False)
                    }
                ]
            })

        if tool_name == "search_naver_blog":
            query = arguments.get("query", "")
            result = search_blog(query)
            return success({
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False)
                    }
                ]
            })

        if tool_name == "summarize_naver_blog":
            query = arguments.get("query", "")
            result = summarize_blog(query)
            return success({
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False)
                    }
                ]
            })

        return error(-32601, "Tool not found", {"tool": tool_name})

    return error(-32601, "Method not found", {"method": method})