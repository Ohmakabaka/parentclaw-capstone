"""Local, single-process model settings. Only replace .env after a successful probe."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from dotenv import set_key
from fastapi import HTTPException
from pydantic import BaseModel, SecretStr

from .providers import OfflineProvider, OpenAIProvider, ProviderError


class ModelSettings(BaseModel):
    online: bool
    endpoint: str = ''
    model: str = ''
    key: SecretStr = SecretStr('')


def save_settings(path: Path, data: ModelSettings, previous: ModelSettings):
    updates = {'MODEL_PROVIDER': 'openai' if data.online else 'offline'}
    candidate = OfflineProvider()
    if data.online:
        url = data.endpoint.strip().rstrip('/')
        model = data.model.strip()
        key = data.key.get_secret_value().strip()
        try:
            parts = urlsplit(url)
            valid = parts.hostname and parts.scheme == 'https' and parts.port != 0
        except ValueError:
            valid = False
        if (not valid or parts.username is not None or parts.query or parts.fragment
                or any(c.isspace() for c in url) or url.endswith('/chat/completions')):
            raise HTTPException(422, '请填写 HTTPS 基础地址，去掉账号、查询参数和 /chat/completions。')
        if not key and url != previous.endpoint.rstrip('/'):
            raise HTTPException(422, '更换服务地址时，请重新填写对应的 API Key。')
        key = key or previous.key.get_secret_value()
        if not key or not key.isascii() or not key.isprintable() or not model:
            raise HTTPException(422, '请检查模型名称和 API Key。')
        updates.update(MODEL_BASE_URL=url, MODEL_NAME=model, MODEL_API_KEY=key)
        if any('\n' in v or '\r' in v or '${' in v for v in updates.values()):
            raise HTTPException(422, '设置中不能包含换行或变量引用。')
        candidate = OpenAIProvider(url, key, model)
        try:
            candidate.reply({}, [], [], '连接测试，请只回复“收到”。', generic=True)
        except ProviderError as exc:
            raise HTTPException(502, str(exc)) from exc

    try:
        with TemporaryDirectory(dir=path.parent, prefix='.env.') as folder:
            tmp = Path(folder) / 'settings'
            if path.exists():
                tmp.write_bytes(path.read_bytes())
            for name, value in updates.items():
                set_key(str(tmp), name, value)
            tmp.chmod(0o600)
            tmp.replace(path)
    except OSError as exc:
        raise HTTPException(500, '本地配置未保存，请检查文件写入权限。') from exc
    return candidate
