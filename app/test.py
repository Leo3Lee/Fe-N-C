from app.db import SessionLocal, engine, Base
from app.models import Structure
import uuid

Base.metadata.create_all(bind=engine)

db = SessionLocal()
s = Structure(formula="FeN4C10", site_type="FeN4C10", tags=["demo"], slab_normal=[0,0,1])
db.add(s); db.commit(); db.refresh(s)
assert isinstance(s.id, uuid.UUID)
print("OK:", s.id, s.tags, s.slab_normal)
db.close()