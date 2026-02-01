"""
Authentication Module - Secure Login/Signup System
===================================================
Features:
- JWT Access Tokens (30 min expiry)
- Refresh Tokens (7 days, stored in DB)
- Role-Based Access Control (Admin/Client)
- Account Lockout after failed attempts
- Login Audit Trail
- Password Strength Validation
"""

from fastapi import APIRouter, HTTPException, Depends, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List
from datetime import datetime, timedelta
import hashlib
import secrets
import re
import jwt
import bcrypt
import os

# Import audit module lazily to avoid circular import
# audit is imported inside functions that need it

# =============================================
# Configuration
# =============================================

# JWT Settings - In production, use environment variables!
JWT_SECRET = os.getenv("JWT_SECRET", "your-super-secret-key-change-in-production-min-32-chars!")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7

# Security Settings
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
MIN_PASSWORD_LENGTH = 8

# =============================================
# Router Setup
# =============================================

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
security = HTTPBearer()

# Database pool will be set from main.py
db_pool = None

def set_db_pool(pool):
    global db_pool
    db_pool = pool

async def get_db():
    if not db_pool:
        raise HTTPException(status_code=503, detail="Database not available")
    return db_pool

# =============================================
# Pydantic Models
# =============================================

class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=100)
    full_name: str = Field(..., min_length=2, max_length=255)
    phone: Optional[str] = Field(None, max_length=15)

    @validator('password')
    def validate_password(cls, v):
        if len(v) < MIN_PASSWORD_LENGTH:
            raise ValueError(f'Password must be at least {MIN_PASSWORD_LENGTH} characters')
        if not re.search(r'[A-Z]', v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not re.search(r'[a-z]', v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not re.search(r'\d', v):
            raise ValueError('Password must contain at least one digit')
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            raise ValueError('Password must contain at least one special character')
        return v

    @validator('phone')
    def validate_phone(cls, v):
        if v and not re.match(r'^\d{10,15}$', v):
            raise ValueError('Phone must be 10-15 digits')
        return v

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict

class RefreshRequest(BaseModel):
    refresh_token: str

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=100)

    @validator('new_password')
    def validate_password(cls, v):
        if len(v) < MIN_PASSWORD_LENGTH:
            raise ValueError(f'Password must be at least {MIN_PASSWORD_LENGTH} characters')
        if not re.search(r'[A-Z]', v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not re.search(r'[a-z]', v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not re.search(r'\d', v):
            raise ValueError('Password must contain at least one digit')
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            raise ValueError('Password must contain at least one special character')
        return v

class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    phone: Optional[str]
    last_login: Optional[datetime]
    created_at: datetime

class MessageResponse(BaseModel):
    message: str

# =============================================
# Password Hashing
# =============================================

def hash_password(password: str) -> str:
    """Hash password using bcrypt with high cost factor"""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against hash"""
    return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))

# =============================================
# Token Generation
# =============================================

def create_access_token(user_id: int, email: str, role: str) -> str:
    """Create JWT access token"""
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "type": "access",
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def create_refresh_token() -> str:
    """Create secure refresh token"""
    return secrets.token_urlsafe(64)

def hash_token(token: str) -> str:
    """Hash refresh token for storage"""
    return hashlib.sha256(token.encode()).hexdigest()

def decode_access_token(token: str) -> dict:
    """Decode and validate JWT access token"""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

# =============================================
# Authentication Dependencies
# =============================================

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated user from token"""
    token = credentials.credentials
    payload = decode_access_token(token)

    pool = await get_db()
    async with pool.acquire() as conn:
        user = await conn.fetchrow(
            "SELECT id, email, full_name, role, is_active FROM users WHERE id = $1",
            int(payload["sub"])
        )

        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        if not user["is_active"]:
            raise HTTPException(status_code=401, detail="Account is deactivated")

        return dict(user)

async def require_admin(current_user: dict = Depends(get_current_user)):
    """Require admin role"""
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user

async def require_client(current_user: dict = Depends(get_current_user)):
    """Require client role (or admin)"""
    if current_user["role"] not in ["admin", "client"]:
        raise HTTPException(status_code=403, detail="Access denied")
    return current_user

# =============================================
# Audit Logging
# =============================================

async def log_login_attempt(
    pool, email: str, user_id: int = None, ip: str = None,
    user_agent: str = None, status: str = "success", reason: str = None
):
    """Log login attempt for security audit"""
    await pool.execute(
        """INSERT INTO login_audit (user_id, email, ip_address, user_agent, status, failure_reason)
           VALUES ($1, $2, $3, $4, $5, $6)""",
        user_id, email, ip, user_agent, status, reason
    )

# =============================================
# Auth Endpoints
# =============================================

@router.post("/signup", response_model=MessageResponse, status_code=201)
async def signup(request: Request, data: SignupRequest):
    """
    Register a new user account.
    - Default role is 'client'
    - Password must be strong (uppercase, lowercase, digit, special char)
    """
    import audit  # Lazy import to avoid circular dependency
    pool = await get_db()

    async with pool.acquire() as conn:
        # Check if email already exists
        existing = await conn.fetchval(
            "SELECT id FROM users WHERE email = $1", data.email.lower()
        )
        if existing:
            raise HTTPException(status_code=400, detail="Email already registered")

        # Hash password
        password_hash = hash_password(data.password)

        # Create user
        user_id = await conn.fetchval(
            """INSERT INTO users (email, password_hash, full_name, phone, role)
               VALUES ($1, $2, $3, $4, 'client') RETURNING id""",
            data.email.lower(), password_hash, data.full_name, data.phone
        )

        # AUDIT: Log signup
        await audit.log_activity(
            pool=pool,
            user={"id": user_id, "email": data.email.lower(), "role": "client"},
            action="SIGNUP",
            resource_type="users",
            resource_id=user_id,
            description=f"New user registered: {data.email.lower()}",
            request=request,
            new_values={"email": data.email.lower(), "full_name": data.full_name, "role": "client"}
        )

        return MessageResponse(message="Account created successfully. Please login.")

@router.post("/login", response_model=TokenResponse)
async def login(request: Request, data: LoginRequest):
    """
    Login with email and password.
    Returns access token and refresh token.
    """
    import audit  # Lazy import to avoid circular dependency
    pool = await get_db()
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")[:255]

    async with pool.acquire() as conn:
        # Get user
        user = await conn.fetchrow(
            """SELECT id, email, password_hash, full_name, role, is_active,
                      failed_login_attempts, locked_until
               FROM users WHERE email = $1""",
            data.email.lower()
        )

        # User not found
        if not user:
            await log_login_attempt(pool, data.email, None, client_ip, user_agent, "failed", "User not found")
            raise HTTPException(status_code=401, detail="Invalid email or password")

        # Check if account is locked
        if user["locked_until"] and user["locked_until"] > datetime.now(user["locked_until"].tzinfo):
            await log_login_attempt(pool, data.email, user["id"], client_ip, user_agent, "locked", "Account locked")
            remaining = (user["locked_until"] - datetime.now(user["locked_until"].tzinfo)).seconds // 60
            raise HTTPException(
                status_code=423,
                detail=f"Account is locked. Try again in {remaining + 1} minutes."
            )

        # Check if account is active
        if not user["is_active"]:
            await log_login_attempt(pool, data.email, user["id"], client_ip, user_agent, "blocked", "Account deactivated")
            raise HTTPException(status_code=401, detail="Account is deactivated")

        # Verify password
        if not verify_password(data.password, user["password_hash"]):
            # Increment failed attempts
            await conn.execute("SELECT increment_failed_login($1)", data.email.lower())
            await log_login_attempt(pool, data.email, user["id"], client_ip, user_agent, "failed", "Wrong password")
            raise HTTPException(status_code=401, detail="Invalid email or password")

        # Successful login - reset failed attempts
        await conn.execute("SELECT reset_failed_login($1)", data.email.lower())

        # Generate tokens
        access_token = create_access_token(user["id"], user["email"], user["role"])
        refresh_token = create_refresh_token()
        refresh_token_hash = hash_token(refresh_token)

        # Store refresh token
        expires_at = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        await conn.execute(
            """INSERT INTO refresh_tokens (user_id, token_hash, device_info, ip_address, expires_at)
               VALUES ($1, $2, $3, $4, $5)""",
            user["id"], refresh_token_hash, user_agent[:255], client_ip, expires_at
        )

        # Log successful login
        await log_login_attempt(pool, data.email, user["id"], client_ip, user_agent, "success", None)

        # AUDIT: Log login to main audit trail
        await audit.log_activity(
            pool=pool,
            user={"id": user["id"], "email": user["email"], "role": user["role"]},
            action="LOGIN",
            resource_type="session",
            description=f"User logged in: {user['email']}",
            request=request
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user={
                "id": user["id"],
                "email": user["email"],
                "full_name": user["full_name"],
                "role": user["role"]
            }
        )

@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(request: Request, data: RefreshRequest):
    """
    Get new access token using refresh token.
    """
    pool = await get_db()
    token_hash = hash_token(data.refresh_token)

    async with pool.acquire() as conn:
        # Find token
        token_record = await conn.fetchrow(
            """SELECT rt.id, rt.user_id, rt.expires_at, rt.is_revoked,
                      u.email, u.full_name, u.role, u.is_active
               FROM refresh_tokens rt
               JOIN users u ON rt.user_id = u.id
               WHERE rt.token_hash = $1""",
            token_hash
        )

        if not token_record:
            raise HTTPException(status_code=401, detail="Invalid refresh token")

        if token_record["is_revoked"]:
            raise HTTPException(status_code=401, detail="Token has been revoked")

        if token_record["expires_at"] < datetime.utcnow().replace(tzinfo=token_record["expires_at"].tzinfo):
            raise HTTPException(status_code=401, detail="Refresh token has expired")

        if not token_record["is_active"]:
            raise HTTPException(status_code=401, detail="Account is deactivated")

        # Generate new access token
        access_token = create_access_token(
            token_record["user_id"],
            token_record["email"],
            token_record["role"]
        )

        # Optionally rotate refresh token (more secure)
        new_refresh_token = create_refresh_token()
        new_token_hash = hash_token(new_refresh_token)
        new_expires = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

        # Revoke old, create new
        await conn.execute(
            "UPDATE refresh_tokens SET is_revoked = TRUE WHERE id = $1",
            token_record["id"]
        )
        await conn.execute(
            """INSERT INTO refresh_tokens (user_id, token_hash, device_info, ip_address, expires_at)
               VALUES ($1, $2, $3, $4, $5)""",
            token_record["user_id"], new_token_hash,
            request.headers.get("user-agent", "")[:255],
            request.client.host if request.client else None,
            new_expires
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh_token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user={
                "id": token_record["user_id"],
                "email": token_record["email"],
                "full_name": token_record["full_name"],
                "role": token_record["role"]
            }
        )

@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    data: RefreshRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Logout - revoke refresh token.
    """
    import audit  # Lazy import to avoid circular dependency
    pool = await get_db()
    token_hash = hash_token(data.refresh_token)

    async with pool.acquire() as conn:
        result = await conn.execute(
            """UPDATE refresh_tokens SET is_revoked = TRUE
               WHERE token_hash = $1 AND user_id = $2""",
            token_hash, current_user["id"]
        )

    # AUDIT: Log logout
    await audit.log_activity(
        pool=pool,
        user=current_user,
        action="LOGOUT",
        resource_type="session",
        description=f"User logged out: {current_user['email']}",
        request=request
    )

    return MessageResponse(message="Logged out successfully")

@router.post("/logout-all", response_model=MessageResponse)
async def logout_all_devices(current_user: dict = Depends(get_current_user)):
    """
    Logout from all devices - revoke all refresh tokens.
    """
    pool = await get_db()

    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE refresh_tokens SET is_revoked = TRUE WHERE user_id = $1",
            current_user["id"]
        )

    return MessageResponse(message="Logged out from all devices")

@router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: dict = Depends(get_current_user)):
    """
    Get current authenticated user's information.
    """
    pool = await get_db()

    async with pool.acquire() as conn:
        user = await conn.fetchrow(
            """SELECT id, email, full_name, role, is_active, phone, last_login, created_at
               FROM users WHERE id = $1""",
            current_user["id"]
        )

        return UserResponse(**dict(user))

@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    request: Request,
    data: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Change password for current user.
    """
    import audit  # Lazy import to avoid circular dependency
    pool = await get_db()

    async with pool.acquire() as conn:
        # Get current password hash
        user = await conn.fetchrow(
            "SELECT password_hash FROM users WHERE id = $1",
            current_user["id"]
        )

        # Verify current password
        if not verify_password(data.current_password, user["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect")

        # Check new password is different
        if data.current_password == data.new_password:
            raise HTTPException(status_code=400, detail="New password must be different")

        # Update password
        new_hash = hash_password(data.new_password)
        await conn.execute(
            """UPDATE users SET password_hash = $1, password_changed_at = CURRENT_TIMESTAMP
               WHERE id = $2""",
            new_hash, current_user["id"]
        )

        # Revoke all refresh tokens (force re-login)
        await conn.execute(
            "UPDATE refresh_tokens SET is_revoked = TRUE WHERE user_id = $1",
            current_user["id"]
        )

    # AUDIT: Log password change
    await audit.log_activity(
        pool=pool,
        user=current_user,
        action="PASSWORD_CHANGE",
        resource_type="users",
        resource_id=current_user["id"],
        description=f"Password changed: {current_user['email']}",
        request=request
    )

    return MessageResponse(message="Password changed successfully. Please login again.")

# =============================================
# Admin Endpoints
# =============================================

@router.get("/admin/users", response_model=List[UserResponse])
async def list_all_users(
    skip: int = 0,
    limit: int = 50,
    admin: dict = Depends(require_admin)
):
    """
    [Admin Only] List all users.
    """
    pool = await get_db()

    async with pool.acquire() as conn:
        users = await conn.fetch(
            """SELECT id, email, full_name, role, is_active, phone, last_login, created_at
               FROM users ORDER BY created_at DESC OFFSET $1 LIMIT $2""",
            skip, limit
        )

        return [UserResponse(**dict(u)) for u in users]

@router.post("/admin/create-admin", response_model=MessageResponse)
async def create_admin_user(
    data: SignupRequest,
    admin: dict = Depends(require_admin)
):
    """
    [Admin Only] Create a new admin user.
    """
    pool = await get_db()

    async with pool.acquire() as conn:
        existing = await conn.fetchval(
            "SELECT id FROM users WHERE email = $1", data.email.lower()
        )
        if existing:
            raise HTTPException(status_code=400, detail="Email already registered")

        password_hash = hash_password(data.password)

        await conn.execute(
            """INSERT INTO users (email, password_hash, full_name, phone, role)
               VALUES ($1, $2, $3, $4, 'admin')""",
            data.email.lower(), password_hash, data.full_name, data.phone
        )

    return MessageResponse(message="Admin user created successfully")

@router.put("/admin/users/{user_id}/toggle-active", response_model=MessageResponse)
async def toggle_user_active(
    user_id: int,
    admin: dict = Depends(require_admin)
):
    """
    [Admin Only] Activate/Deactivate a user account.
    """
    pool = await get_db()

    async with pool.acquire() as conn:
        user = await conn.fetchrow(
            "SELECT id, is_active, role FROM users WHERE id = $1", user_id
        )

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        if user["role"] == "admin" and user["id"] != admin["id"]:
            # Prevent deactivating other admins (optional security)
            pass

        new_status = not user["is_active"]
        await conn.execute(
            "UPDATE users SET is_active = $1 WHERE id = $2",
            new_status, user_id
        )

        # Revoke all tokens if deactivating
        if not new_status:
            await conn.execute(
                "UPDATE refresh_tokens SET is_revoked = TRUE WHERE user_id = $1",
                user_id
            )

    status_text = "activated" if new_status else "deactivated"
    return MessageResponse(message=f"User {status_text} successfully")

@router.get("/admin/login-audit")
async def get_login_audit(
    skip: int = 0,
    limit: int = 100,
    admin: dict = Depends(require_admin)
):
    """
    [Admin Only] View login audit trail.
    """
    pool = await get_db()

    async with pool.acquire() as conn:
        audits = await conn.fetch(
            """SELECT la.id, la.email, u.full_name, la.ip_address, la.status,
                      la.failure_reason, la.created_at
               FROM login_audit la
               LEFT JOIN users u ON la.user_id = u.id
               ORDER BY la.created_at DESC
               OFFSET $1 LIMIT $2""",
            skip, limit
        )

        return [dict(a) for a in audits]

@router.get("/admin/active-sessions")
async def get_active_sessions(admin: dict = Depends(require_admin)):
    """
    [Admin Only] View all active sessions.
    """
    pool = await get_db()

    async with pool.acquire() as conn:
        sessions = await conn.fetch(
            """SELECT rt.id, u.id as user_id, u.email, u.full_name, u.role,
                      rt.device_info, rt.ip_address, rt.created_at as session_started, rt.expires_at
               FROM refresh_tokens rt
               JOIN users u ON rt.user_id = u.id
               WHERE rt.is_revoked = FALSE AND rt.expires_at > CURRENT_TIMESTAMP
               ORDER BY rt.created_at DESC"""
        )

        return [dict(s) for s in sessions]
