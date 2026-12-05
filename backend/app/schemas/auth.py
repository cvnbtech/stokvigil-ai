from typing import Optional
from pydantic import BaseModel

class RegisterDeviceRequest(BaseModel):
    user_id: str
    fcm_device_token: Optional[str] = None
    fcm_enabled: Optional[bool] = None
    telegram_chat_id: Optional[str] = None
    telegram_enabled: Optional[bool] = None
    alert_sensitivity: Optional[str] = None  # 'HIGH', 'ALL', 'FII'
    execution_mode: Optional[str] = None  # 'INSTANT', 'CONFIRM', 'PAPER_TRADING', 'SEMI_AUTOMATED'
    demat_auto_sync: Optional[bool] = None
    tnc_accepted: Optional[bool] = True
    max_daily_loss_inr: Optional[float] = None

class SaveCredentialsRequest(BaseModel):
    user_id: str
    session_token: str
    broker: str = "icici"
    client_id: Optional[str] = None
    api_key: Optional[str] = None

class DeleteAccountRequest(BaseModel):
    user_id: str
