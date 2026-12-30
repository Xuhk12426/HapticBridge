import dataclasses
import random
import unittest
from guard import (License, Source, Provenance, Event, Policy, build_registry, filter_pool,
                   preflight, STEMS, filter_fma_metadata, filter_fma_frame, PINNED_COMMIT,
                   PINNED_SHA256, CODE_LICENSE_URL)
from upstream_audit import metadata_fixture, locate_defect


def lic(family="CC-BY-4.0", url="https://creativecommons.org/licenses/by/4.0/"):
    return License(family, family, url, "fixture:source-rights", "Fixture credit", "Fixture holder", True)


def src(role, identity=None, **kwargs):
    return Source(identity or role, "fixture family", role, lic(), lic(),
                  "fixture:ML-review", True, **kwargs)


def records():
    return [src(role) for role in sorted(STEMS)]


def prov():
    return Provenance(PINNED_COMMIT, lic("Apache-2.0", CODE_LICENSE_URL),
                      lic("CC-BY-SA-4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
                      generator_source_sha256=PINNED_SHA256)


def all_events():
    return [Event(role, role) for role in sorted(STEMS)]


class GuardTests(unittest.TestCase):
    def assess(self, sources=None, events=None, policy=Policy.MIXTURE_BY_SA_4, provenance=None):
        return preflight(all_events() if events is None else events,
                         build_registry(records() if sources is None else sources),
                         prov() if provenance is None else provenance, policy)

    def test_candidate_not_execution_authority(self):
        d = self.assess()
        self.assertTrue(d.legal_candidate)
        self.assertFalse(d.audio_acquisition_allowed)
        self.assertFalse(d.model_distribution_reviewed)
        p = dataclasses.replace(prov(), model_distribution_reviewed=True, model_provenance_ref="fixture:model")
        d = self.assess(provenance=p)
        self.assertTrue(d.model_distribution_reviewed)
        self.assertFalse(d.audio_acquisition_allowed)

    def test_every_stem_and_every_source(self):
        for role in STEMS:
            sources = [s for s in records() if s.role != role]
            self.assertFalse(self.assess(sources).legal_candidate)
            self.assertFalse(self.assess(events=[e for e in all_events() if e.stem != role]).legal_candidate)
        self.assertFalse(self.assess(events=all_events()+[Event("music","absent")]).legal_candidate)
        self.assertFalse(self.assess(events=all_events()+[Event("music","speech")]).legal_candidate)

    def test_restricted_unknown_and_incompatible_families(self):
        for family, url in (
            ("CC-BY-NC-4.0","https://creativecommons.org/licenses/by-nc/4.0/"),
            ("CC-BY-ND-4.0","https://creativecommons.org/licenses/by-nd/4.0/"),
            ("CC-BY-SA-1.0","https://creativecommons.org/licenses/by-sa/1.0/"),
            ("OAL-1.0","https://www.eff.org/pages/open-audio-license"),
            ("OAL-2.0","https://www.eff.org/pages/open-audio-license"),
            ("FAL-1.2","https://artlibre.org/licence/lal/en/"),
            ("PDM","https://creativecommons.org/publicdomain/mark/1.0/"),
            ("unknown","https://example.invalid/"),
            ("CC-BY-4.0","https://creativecommons.org.evil.test/licenses/by/4.0/"),
            ("CC-BY-4.0","https://creativecommons.org/licenses/by-nc/4.0/"),
        ):
            for layer in ("recording","content"):
                with self.subTest(family=family, layer=layer):
                    bad = dataclasses.replace(src("music"), **{layer:lic(family,url)})
                    sources = [bad if s.role == "music" else s for s in records()]
                    self.assertFalse(self.assess(sources).legal_candidate)

    def test_cc0_by_sa_fal_and_independent_policy(self):
        for family,url,permissive in (
            ("CC0-1.0","https://creativecommons.org/publicdomain/zero/1.0/",True),
            ("CC-BY-3.0","http://creativecommons.org/licenses/by/3.0/us/",True),
            ("CC-BY-SA-3.0","https://creativecommons.org/licenses/by-sa/3.0/us/",False),
            ("FAL-1.3","https://artlibre.org/licence/lal/en/",False),
        ):
            changed = dataclasses.replace(src("music"),content=lic(family,url))
            ss = [changed if s.role == "music" else s for s in records()]
            self.assertTrue(self.assess(ss).legal_candidate)
            self.assertEqual(self.assess(ss,policy=Policy.PERMISSIVE_ONLY).legal_candidate,permissive)

    def test_evidence_attribution_model_missing(self):
        for field,value in (("reviewed",False),("evidence_ref",""),("rights_holder",""),("attribution","")):
            changed = dataclasses.replace(src("speech"),recording=dataclasses.replace(lic(),**{field:value}))
            self.assertFalse(self.assess([changed if s.role=="speech" else s for s in records()]).legal_candidate)
        changed = dataclasses.replace(src("speech"), ml_review_complete=False)
        self.assertFalse(self.assess([changed if s.role=="speech" else s for s in records()]).legal_candidate)
        self.assertFalse(self.assess(provenance=dataclasses.replace(prov(),generator_commit="")).legal_candidate)
        self.assertFalse(self.assess(provenance=dataclasses.replace(prov(),generator_commit="b"*40)).legal_candidate)
        self.assertFalse(self.assess(provenance=dataclasses.replace(prov(),generator_source_sha256="a"*64)).legal_candidate)
        self.assertFalse(self.assess(provenance=dataclasses.replace(prov(),code_license=lic("Apache-2.0","https://example.invalid/"))).legal_candidate)
        self.assertFalse(self.assess(provenance=dataclasses.replace(prov(),dataset_license=lic())).legal_candidate)
        self.assertFalse(self.assess(provenance=dataclasses.replace(prov(),code_license=lic())).legal_candidate)

    def test_duplicate_alias_keeps_selection_distribution(self):
        one = src("music","music-1",aliases=("music-alias",))
        two = src("music","music-2")
        r=build_registry([one,one,two])
        pool=["music-2","music-alias","music-1","music-2"]
        filtered=filter_pool(pool,r,Policy.MIXTURE_BY_SA_4,role="music")
        self.assertEqual(pool,filtered)
        self.assertEqual(random.Random(231).choices(pool,k=500),random.Random(231).choices(filtered,k=500))
        self.assertEqual(filter_pool(["unknown"]+pool,r,Policy.MIXTURE_BY_SA_4,role="music"),pool)
        with self.assertRaises(ValueError):
            build_registry([one,src("music","music-alias")])

    def test_metadata_adapter_no_laundering(self):
        sources = [src("music","fma:1"),src("music","fma:2")]
        r = build_registry(sources)
        good = dict(source_id="fma:1",license_usage="com",license_family="CC-BY-4.0",
                    license_url=lic().url,license_label=lic().label)
        second = dict(good,source_id="fma:2")
        rows=[second,dict(good,license_usage="nc"),good,dict(good,source_id="unknown"),
              dict(good,license_url="https://creativecommons.org/licenses/by-nc/4.0/"),
              dict(good,license_label="Attribution NonCommercial"),good]
        self.assertEqual(filter_fma_metadata(rows,r,Policy.MIXTURE_BY_SA_4,
                         upstream_license_filter={"com"}),[second,good,good])
        with self.assertRaises(ValueError):
            filter_fma_metadata(rows,r,Policy.MIXTURE_BY_SA_4,upstream_license_filter=None)

    def test_pd_claim_and_label_not_laundering(self):
        for bad in (
            lic("PD-verified","https://creativecommons.org/publicdomain/mark/1.0/"),
            lic("PD-verified","https://creativecommons.org/licenses/by-nc/4.0/"),
            dataclasses.replace(lic(),label="Attribution NonCommercial 4.0"),
        ):
            ss=[dataclasses.replace(s,recording=bad) if s.role=="music" else s for s in records()]
            self.assertFalse(self.assess(ss).legal_candidate)
        good=dataclasses.replace(lic("PD-verified","https://example.invalid/fixture-historical-rights"),
                                 label="Public Domain (independently verified)")
        ss=[dataclasses.replace(s,recording=good) if s.role=="music" else s for s in records()]
        self.assertTrue(self.assess(ss).legal_candidate)
        self.assertFalse(self.assess(ss).audio_acquisition_allowed)

    def test_exact_label_version_and_jurisdiction(self):
        for bad in (
            dataclasses.replace(lic(),label="unknown"),
            dataclasses.replace(lic(),label="CC0 1.0 Universal"),
            dataclasses.replace(lic(),label="Attribution 3.0 International"),
            dataclasses.replace(lic("CC-BY-3.0","https://creativecommons.org/licenses/by/3.0/us/"),
                                label="Attribution 3.0 France"),
            lic("CC-BY-4.0","https://creativecommons.org/licenses/by/4.0/us/"),
            lic("CC-BY-3.0","https://creativecommons.org/licenses/by/3.0/zz/"),
        ):
            ss=[dataclasses.replace(s,recording=bad) if s.role=="music" else s for s in records()]
            self.assertFalse(self.assess(ss).legal_candidate,bad)
        observed_variants = [
            ("Attribution", "https://creativecommons.org/licenses/by/4.0/", "CC-BY-4.0"),
            ("Creative Commons Attribution", "http://creativecommons.org/licenses/by/3.0/", "CC-BY-3.0"),
            ("Attribution-Share Alike 3.0 United States","http://creativecommons.org/licenses/by-sa/3.0/us/","CC-BY-SA-3.0"),
            ("Attribution 2.0 UK: England ","http://creativecommons.org/licenses/by/2.0/uk/","CC-BY-2.0"),
            ("Attribution 1.0 Finland","http://creativecommons.org/licenses/by/1.0/fi/","CC-BY-1.0"),
            ("Attribution-ShareAlike 2.5 Portugal","http://creativecommons.org/licenses/by-sa/2.5/pt/","CC-BY-SA-2.5"),
            ("Art Libre","http://artlibre.org/licence/lal/en","FAL-1.3"),
        ]
        for label,url,family in observed_variants:
            good=dataclasses.replace(lic(family,url),label=label)
            ss=[dataclasses.replace(s,recording=good) if s.role=="music" else s for s in records()]
            self.assertTrue(self.assess(ss).legal_candidate,good)

    def test_pandas_metadata_frame_retains_positions_and_seed(self):
        import pandas as pd
        r=build_registry([src("music","fma:1"),src("music","fma:2")])
        good=dict(id=1,license_usage="com",license_url=lic().url)
        second=dict(good,id=2)
        frame=pd.DataFrame([second,good,second,dict(good,id=3),dict(good,license_usage="nc"),
                            dict(good,license_url="https://creativecommons.org/licenses/by-nd/4.0/"),good],
                            index=[4,4,7,8,8,9,4])
        out=filter_fma_frame(frame,r,Policy.MIXTURE_BY_SA_4,
                             declared_labels={1:lic().label,2:lic().label},
                             upstream_license_filter={"com"})
        pd.testing.assert_frame_equal(out,frame.iloc[[0,1,2,6]])
        old=frame.iloc[[0,1,2,6]]["id"].tolist()
        self.assertEqual(random.Random(33).choices(old,k=500),random.Random(33).choices(out["id"].tolist(),k=500))
        denied=filter_fma_frame(frame,r,Policy.MIXTURE_BY_SA_4,
                                declared_labels={1:"unknown",2:"CC0 1.0 Universal"},
                                upstream_license_filter={"com"})
        self.assertTrue(denied.empty)

    def test_early_return_fixture(self):
        rows=[(1,"com"),(2,"nc"),(3,"unknown")]
        self.assertEqual(metadata_fixture(rows,{"com"},False),rows)
        self.assertEqual(metadata_fixture(rows,{"com"},True),[rows[0]])
        with self.assertRaises(ValueError):
            locate_defect(b"synthetic invalid upstream")

if __name__=="__main__":
    unittest.main()
