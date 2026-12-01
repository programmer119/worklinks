import sys, pathlib, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
from collect_developing import ungm_parse,ungm_deadline
class PublicHTTP(unittest.TestCase):
 def test_real_markup_contract(self):
  raw="""<div class="tableRow dataRow notice-table" data-noticeid="324117">
  <div class="tableCell resultOptions"></div><div class="tableCell resultTitle"><span class="ungm-title">Software development</span><a href="/Public/Notice/324117"></a></div>
  <div class="tableCell resultInfo1 deadline" data-description="Deadline"><span>07-Dec-2026 12:00 (GMT -4.00)</span><span class="remainingDaysToDeadline">6.25</span></div>
  <div class="tableCell"><span>30-Nov-2026</span></div><div class="tableCell resultAgency">UNDP</div>
  <div class="tableCell">Request for proposal</div><div class="tableCell resultInfo1" data-description="Reference">UNDP-UKR-01884,1</div><div class="tableCell">Ukraine</div></div>"""
  rows,_=ungm_parse(raw,{"Ukraine":"UKR"})
  self.assertEqual(len(rows),1)
  r=rows[0]
  self.assertEqual((r["id"],r["countries"],r["deadline"],r["buyer"],r["reference"]),("324117",["UKR"],"2026-12-07T12:00:00-04:00","UNDP","UNDP-UKR-01884,1"))
  self.assertEqual(ungm_parse(raw,{})[0][0]["countries"],[])
  with self.assertRaises(ValueError):ungm_parse(raw+raw,{"Ukraine":"UKR"})
  with self.assertRaises(ValueError):ungm_parse(raw.replace("resultAgency","wrong"),{"Ukraine":"UKR"})
 def test_time_zone(self):
  self.assertEqual(ungm_deadline("07-Dec-2026 12:00 (GMT +5.30)"),"2026-12-07T12:00:00+05:30")
if __name__=="__main__":unittest.main(verbosity=2)
