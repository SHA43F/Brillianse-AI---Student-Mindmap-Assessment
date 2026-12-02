"""Local and cloud launcher. Run from the repository root."""
import argparse, os
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description='Run Student Mindmap')
    p.add_argument('--local-demo',action='store_true',help='Fixed synthetic demo codes; loopback only')
    p.add_argument('--host',default=None)
    p.add_argument('--port',type=int,default=None)
    args=p.parse_args()
    root=Path(__file__).resolve().parent.parent; os.chdir(root)
    if args.local_demo:
        if args.host not in (None,'127.0.0.1','localhost'):p.error('Local demo must bind to loopback')
        os.environ['DEMO_MODE']='1';os.environ.setdefault('AI_MODE','offline')
    elif os.environ.get('HOSTED_DEMO')=='1' or os.environ.get('RENDER')=='true':
        os.environ['DEMO_MODE']='0'
    Path('data').mkdir(exist_ok=True)
    os.environ.setdefault('DATABASE_URL','sqlite:///data/mindmap.db')
    os.environ.setdefault('ASSET_DIR','data/assets')
    url=os.environ['DATABASE_URL']
    # Managed hosts commonly provide postgres:// or postgresql://; use installed psycopg3.
    if url.startswith('postgres://'):os.environ['DATABASE_URL']='postgresql+psycopg://'+url[len('postgres://'):]
    elif url.startswith('postgresql://'):os.environ['DATABASE_URL']='postgresql+psycopg://'+url[len('postgresql://'):]
    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(root/'alembic.ini')),'head')
    import uvicorn
    host=args.host or ('0.0.0.0' if os.getenv('HOSTED_DEMO')=='1' or os.getenv('RENDER')=='true' else '127.0.0.1')
    port=args.port or int(os.getenv('PORT','8000'))
    uvicorn.run('mindmap.api:app',host=host,port=port,workers=1)

if __name__=='__main__':main()
