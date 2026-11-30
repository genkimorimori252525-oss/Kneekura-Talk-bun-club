"""Optional bridge to an already-installed ymm4MCP server. Dry-run by default."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path

async def main(args):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    server=Path(args.server).resolve()
    python=Path(args.python).resolve() if args.python else server.parent/".venv"/"Scripts"/"python.exe"
    if not server.is_file() or not python.is_file(): raise FileNotFoundError("ymm4MCP server.py / Python の場所を確認")
    bundle=Path(args.bundle).resolve()
    paths=sorted(bundle.glob("ymm4_edit_plan*.json")) if bundle.is_dir() else [bundle]
    if not paths: raise ValueError("連携パックに EditPlan がありません")
    async with stdio_client(StdioServerParameters(command=str(python),args=[str(server)],env=dict(os.environ),cwd=str(server.parent))) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            async def call(arguments):
                res=await session.call_tool("ymm4_interact",arguments)
                if res.isError: raise RuntimeError(str(res.content))
                if getattr(res,"structuredContent",None) and isinstance(res.structuredContent,dict):
                    return res.structuredContent
                for part in res.content:
                    if getattr(part,"type",None)=="text":
                        try: return json.loads(part.text)
                        except ValueError: pass
                raise RuntimeError("YMM4 MCPからJSON応答を取得できません")
            for path in paths:
                raw=path.read_bytes(); plan=json.loads(raw)
                key="talkbun-"+hashlib.sha256(raw).hexdigest()
                common={"plan":plan,"idempotency_key":key,"check_project_settings":True}
                preview=await call(dict(common,action="plan_edit"))
                print(json.dumps(preview,ensure_ascii=False,indent=2))
                if preview.get("passed") is not True: raise RuntimeError("計画が検証に不合格。適用を中止")
                if not args.apply: continue
                if not preview.get("plan_hash") or not preview.get("snapshot_hash"):
                    raise RuntimeError("検証ハッシュを取得できません")
                result=await call(dict(common,action="apply_edit",atomic_scenes=True,
                         expected_plan_hash=preview["plan_hash"],expected_snapshot_hash=preview["snapshot_hash"]))
                print(json.dumps(result,ensure_ascii=False,indent=2))
                if result.get("success") is not True: raise RuntimeError("配置失敗。再適用前にYMM4を確認してください")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("bundle",help="連携パックのフォルダまたはEditPlan JSON")
    p.add_argument("--server",required=True,help="インストール済みymm4MCPのserver.py")
    p.add_argument("--python",help="ymm4MCPサーバー用Python（省略時はserver.py隣の.venv）")
    p.add_argument("--apply",action="store_true",help="明示指定時のみ実際に編集")
    args=p.parse_args()
    if args.apply and input("新規の保存済みYMM4プロジェクトに配置します。続行するには YES: ")!="YES":
        raise SystemExit("Cancelled")
    asyncio.run(main(args))
