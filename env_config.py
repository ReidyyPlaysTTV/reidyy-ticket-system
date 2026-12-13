"""Read local .env values without evaluating code or overwriting real environment."""
import os,re
from pathlib import Path
def load_env():
 path=Path(__file__).parent/'.env'
 if path.exists():read_file(path)
 aliases={'RPANEL_HOST':'HOST','RPANEL_PORT':'PORT','RPANEL_PANEL_URL':'PUBLIC_URL','RPANEL_SESSION_SECRET':'SESSION_SECRET','DISCORD_APP_TOKEN':'DISCORD_BOT_TOKEN','ROLE_MANAGEMENT_ID':'BOOTSTRAP_MANAGEMENT_ROLE'}
 for old,new in aliases.items():
  if os.getenv(old) and not os.getenv(new):os.environ[new]=os.environ[old]
def read_file(path):
 for line in path.read_text().splitlines():
  line=line.strip()
  if not line or line.startswith('#') or '='not in line:continue
  name,value=line.split('=',1);name=name.strip();value=value.strip()
  if not re.fullmatch(r'[A-Z][A-Z0-9_]*',name):continue
  if len(value)>=2 and value[0]==value[-1] and value[0] in ['"',"'"]:value=value[1:-1]
  os.environ.setdefault(name,value)
