"""
Create Default Admin User
Run this script once to create the initial admin account.
"""

import asyncio
import asyncpg
import bcrypt

# Database config
DB_CONFIG = {
    "user": "postgres",
    "password": "8003",
    "host": "localhost",
    "port": 5432,
    "database": "client_management"
}

# Default admin credentials - CHANGE THE PASSWORD AFTER FIRST LOGIN!
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "Admin@123"  # Meets password requirements
ADMIN_NAME = "System Admin"

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

async def create_admin():
    conn = await asyncpg.connect(**DB_CONFIG)

    try:
        # Check if admin already exists
        existing = await conn.fetchval(
            "SELECT id FROM users WHERE email = $1", ADMIN_EMAIL
        )

        if existing:
            print(f"Admin user already exists: {ADMIN_EMAIL}")
            return

        # Create admin user
        password_hash = hash_password(ADMIN_PASSWORD)

        await conn.execute(
            """INSERT INTO users (email, password_hash, full_name, role, is_active, is_verified)
               VALUES ($1, $2, $3, 'admin', TRUE, TRUE)""",
            ADMIN_EMAIL, password_hash, ADMIN_NAME
        )

        print("=" * 50)
        print("DEFAULT ADMIN USER CREATED")
        print("=" * 50)
        print(f"Email:    {ADMIN_EMAIL}")
        print(f"Password: {ADMIN_PASSWORD}")
        print("")
        print("IMPORTANT: Change this password immediately after login!")
        print("=" * 50)

    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(create_admin())
