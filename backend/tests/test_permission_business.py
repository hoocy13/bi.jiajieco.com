import unittest
from types import SimpleNamespace
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.deps import get_current_user, require_permission
from app.api.routers import users, roles, exports
from app.db.session import Base, get_db
from app.db.init_db import seed_roles
from app.db.ods import get_ods_db
from app.models.user import User, Permission

class PermissionBusinessTests(unittest.TestCase):
 def setUp(self):
  self.engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
  Base.metadata.create_all(self.engine)
  self.db=Session(self.engine); self.roles=seed_roles(self.db);self.db.commit()
  self.actor=SimpleNamespace(id=99,role=SimpleNamespace(is_active=True,permissions=[]))
  app=FastAPI();app.include_router(users.router,dependencies=[Depends(require_permission('system.users.manage'))]);app.include_router(roles.router,dependencies=[Depends(require_permission('system.roles.manage'))]);app.include_router(exports.router,dependencies=[Depends(require_permission('data.export'))])
  app.dependency_overrides[get_current_user]=lambda:self.actor
  app.dependency_overrides[get_db]=lambda:self.db
  app.dependency_overrides[get_ods_db]=lambda:None
  self.client=TestClient(app)
 def tearDown(self):
  self.client.close();self.db.close();self.engine.dispose()
 def grant(self,*codes):self.actor.role.permissions=[SimpleNamespace(code=c) for c in codes]
 def test_account_manager_can_read_roles_but_cannot_edit_them(self):
  self.grant('system.users.manage')
  result=self.client.get('/users/roles');self.assertEqual(result.status_code,200)
  self.assertTrue(result.json()['data'])
  self.assertEqual(self.client.get('/roles').status_code,403)
  self.assertEqual(self.client.post('/roles',json={'name':'新角色'}).status_code,403)
  self.grant();self.assertEqual(self.client.get('/users/roles').status_code,403)
 def test_editable_roles_survive_repeated_startup(self):
  extra=self.db.query(Permission).filter_by(code='system.models.manage').one()
  for code in ['data_analyst','management','sales','inventory']:
   self.roles[code].permissions=[extra]
  self.db.commit()
  for _ in range(2):
   result=seed_roles(self.db);self.db.commit()
   for code in ['data_analyst','management','sales','inventory']:
    self.assertEqual([p.code for p in result[code].permissions],['system.models.manage'])
   self.assertEqual(len(result['admin'].permissions),16)
 def test_export_alone_does_not_grant_business_data(self):
  self.grant('data.export')
  for dataset in exports.EXPORTERS:
   self.assertEqual(self.client.post('/exports/'+dataset,json={}).status_code,403)

 def test_reservation_export_filters_and_access(self):
  from io import BytesIO
  from zipfile import ZipFile
  from unittest.mock import patch
  self.grant('inventory.view')
  url='/exports/reservation-release'
  self.assertEqual(self.client.post(url,json={}).status_code,403)
  self.grant('inventory.view','data.export')
  self.assertEqual(self.client.post(url,json={'filters':{'sort':'bad'}}).status_code,422)
  for filters in ({},dict(channel='A', warehouse='W', applicant='U', keyword='001', bucket='unknown', sort='remaining', descending=True)):
   rows=[dict(owner_ids='1',warehouse='W',applicant='U',expires_at=None,sku='001',number='N1',product='P1',remaining=2,owners='A',release_type='manual'),
         dict(owner_ids='2',warehouse='Z',applicant='V',expires_at=None,sku='002',number='N2',product='P2',remaining=1,owners='B',release_type='manual')]
   with patch('app.services.reservation_release.channels',return_value=[dict(code='A',channel_id=1)]), patch('app.services.reservation_release.rows',side_effect=[rows,[{}]]):
    response=self.client.post(url,json={'filters':filters})
   self.assertEqual(response.status_code,200)
   with ZipFile(BytesIO(response.content)) as book:
    xml=book.read('xl/worksheets/sheet1.xml').decode()
    self.assertIn('001',xml)
    self.assertEqual('P2' in xml,not filters)

if __name__=='__main__':unittest.main()
