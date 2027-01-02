"""Synthetic authorization and matched-reference guards; no inference/audio/render."""
import copy,unittest
from litecass_cpu_renderer_comparator import CPU_SHA,authorize_source,check_reference_row

class CpuComparatorTests(unittest.TestCase):
    def test_exact_source_scope(self):
        for c,d in CPU_SHA.items():authorize_source(c,d)
        for c,d in ((1320,CPU_SHA[1650]),(1650,'a'*64),(1700,CPU_SHA[1650])):
            with self.assertRaises(ValueError):authorize_source(c,d)
    def row(self):
        return {'index':0,'scene':'000001','segment':0,'segment_start_sample':1024,'source_role_files':{'sfx':{'sha256':'x'}},'sources':[{'families':['scene']}],'window_start':121200,'score_start':126000,'score_end':135600,'real_right_suffix':640,'reference_valid':True,'acoustic_support':{'physical':10},'segment_hashes':{'mix':'a','targets':'b','actual_sfx':'c'},'window_hashes':{'mix':'d','targets':'e','actual_candidate_sfx':'f'},'pcm_issues':{'mixed_baseline':{'invalid_samples':0},'clean_sfx':{'invalid_samples':0},'candidate_sfx':{'invalid_samples':0}},'renderer':{'clean_energy':1.,'baseline_energy':2.,'candidate_energy':3.},'nuisance':{'clean_silent_nuisance_blocks':1,'baseline_nuisance_energy':2.,'candidate_nuisance_energy':3.}}
    def test_candidate_free_but_reference_exact(self):
        gpu=self.row();cpu=copy.deepcopy(gpu)
        cpu['segment_hashes']['actual_sfx']='changed';cpu['window_hashes']['actual_candidate_sfx']='changed';cpu['renderer']['candidate_energy']=5.;cpu['nuisance']['candidate_nuisance_energy']=None;cpu['pcm_issues']['candidate_sfx']['invalid_samples']=3
        check_reference_row(cpu,gpu)
        for change in (lambda x:x['segment_hashes'].update(mix='changed'),lambda x:x.update(score_start=126240),lambda x:x['renderer'].update(clean_energy=1.001),lambda x:x['nuisance'].update(baseline_nuisance_energy=2.001),lambda x:x['pcm_issues']['clean_sfx'].update(invalid_samples=1)):
            bad=copy.deepcopy(cpu);change(bad)
            with self.assertRaises(ValueError):check_reference_row(bad,gpu)
if __name__=='__main__':unittest.main()
