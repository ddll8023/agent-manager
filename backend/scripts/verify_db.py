import sys
import os

# 将 backend/src 添加到 Python 路径以确保可以导入 agent_manager 包
sys.path.append(os.path.join(os.path.dirname(__file__), "../src"))

from agent_manager.db.session import engine, Base
from agent_manager.models.account import Account
from sqlalchemy.orm import sessionmaker

def verify():
    # 创建所有表
    Base.metadata.create_all(engine)
    print("Tables created.")

    # 测试 Session
    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        # 测试 Insert
        new_account = Account(id="1", platform="WorkBuddy", name="Test", account_identifier="test@test.com")
        session.add(new_account)
        session.commit()
        print("Account inserted.")

        # 测试 Select
        account = session.query(Account).filter_by(id="1").first()
        print(f"Retrieved: {account.name}")

        # 清理数据
        session.delete(account)
        session.commit()
        print("Cleanup complete.")
    except Exception as e:
        print(f"Error during verification: {e}")
    finally:
        session.close()

if __name__ == "__main__":
    verify()
