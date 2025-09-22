from sqlalchemy import create_engine, Column, Integer, String, Numeric, Date
from sqlalchemy.orm import declarative_base,sessionmaker
from sqlalchemy.orm import sessionmaker
import pandas as pd
import boto3
from io import BytesIO
DATABASE_TYPE = "postgresql"
DBAPI = "psycopg2"
ENDPOINT = "database-1.cdymyu80qy76.eu-north-1.rds.amazonaws.com" 
USER = "postgres"
PASSWORD = "postgres"
PORT = 5432
DATABASE = "postgres"
DATABASE_URL = f"{DATABASE_TYPE}+{DBAPI}://{USER}:{PASSWORD}@{ENDPOINT}:{PORT}/{DATABASE}"
Base = declarative_base()
class TradeSecurity(Base):
    __tablename__ = "trade_security"
    symbol = Column(String, primary_key=True, nullable=False)
    series = Column(String)
    trade_date = Column(Date, primary_key=True, nullable=False) 
    prev_close = Column(Numeric)
    open_price = Column(Numeric)
    high_price = Column(Numeric)
    low_price = Column(Numeric)
    last_price = Column(Numeric)
    close_price = Column(Numeric)
    avg_price = Column(Numeric)
    ttl_trd_qnty = Column(Numeric)
    turnover_lacs = Column(Numeric)
    no_of_trades = Column(Integer)
    deliv_qty = Column(Numeric)
    deliv_per = Column(Numeric)
    security_name = Column(String)
    category = Column(String)
    last_trade_date = Column(Date)
    face_value = Column(Numeric)
    issue_size = Column(Numeric)
    close_paid_value = Column(Numeric)
    market_cap = Column(Numeric)

def create_database():
    engine = create_engine(DATABASE_URL)
    Base.metadata.create_all(engine)
    return engine

def safe_numeric(val):
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0 

def retrieve_data_s3(bucket: str, bhavcopy_key: str, mcap_key: str, engine):
    try:
        s3 = boto3.client("s3")
        Session = sessionmaker(bind=engine)
        session = Session()
        bhavcopy_objs = s3.list_objects_v2(Bucket=bucket, Prefix=bhavcopy_key + "/")['Contents']
        latest_bhavcopy = max(bhavcopy_objs, key=lambda x: x['LastModified'])
        bhavcopy_obj = s3.get_object(Bucket=bucket, Key=latest_bhavcopy['Key'])
        bhavcopy_data = pd.read_csv(BytesIO(bhavcopy_obj['Body'].read()))
        bhavcopy_data.columns = bhavcopy_data.columns.str.strip().str.upper()
        mcap_objs = s3.list_objects_v2(Bucket=bucket, Prefix=mcap_key + "/")['Contents']
        latest_mcap = max(mcap_objs, key=lambda x: x['LastModified'])
        mcap_obj = s3.get_object(Bucket=bucket, Key=latest_mcap['Key'])
        mcap_data = pd.read_csv(BytesIO(mcap_obj['Body'].read()))
        mcap_data.columns = mcap_data.columns.str.strip().str.upper()
        mcap_data['SYMBOL'] = mcap_data['SYMBOL'].str.strip().str.upper()
        mcap_data['SERIES'] = mcap_data['SERIES'].str.strip().str.upper()
        mcap_data = mcap_data.drop(columns=['DATE'], errors='ignore')

        merged_data = pd.merge(mcap_data, bhavcopy_data, on=["SYMBOL", "SERIES"], how="inner")

        for _, row in merged_data.iterrows():
            trade = TradeSecurity(
                symbol=row.get('SYMBOL'),
                series=row.get('SERIES'),
                trade_date=row.get('TRADE DATE'),
                prev_close=safe_numeric(row.get('PREV_CLOSE')),
                open_price=safe_numeric(row.get('OPEN_PRICE')),
                high_price=safe_numeric(row.get('HIGH_PRICE')),
                low_price=safe_numeric(row.get('LOW_PRICE')),
                last_price=safe_numeric(row.get('LAST_PRICE')),
                close_price=safe_numeric(row.get('CLOSE_PRICE')),
                avg_price=safe_numeric(row.get('AVG_PRICE')),
                ttl_trd_qnty=safe_numeric(row.get('TTL_TRD_QNTY')),
                turnover_lacs=safe_numeric(row.get('TURNOVER_LACS')),
                no_of_trades=int(safe_numeric(row.get('NO_OF_TRADES'))),
                deliv_qty=safe_numeric(row.get('DELIV_QTY')),
                deliv_per=safe_numeric(row.get('DELIV_PER')),
                security_name=row.get('SECURITY NAME'),
                category=row.get('CATEGORY'),
                last_trade_date=row.get('LAST TRADE DATE'),
                face_value=safe_numeric(row.get('FACE VALUE(RS.)')),
                issue_size=safe_numeric(row.get('ISSUE SIZE')),
                close_paid_value=safe_numeric(row.get('CLOSE PRICE/PAID UP VALUE(RS.)')),
                market_cap=safe_numeric(row.get('MARKET CAP(RS.)'))
            )
            session.add(trade)

        session.commit()
        session.close()
        return f"Inserted {len(merged_data)} rows successfully."

    except Exception as e:
        return e