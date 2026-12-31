#!/usr/bin/env python3
"""Controlled arithmetic/protocol fixtures only. No model, media or true user labels."""
import importlib.util, json, os, pathlib, subprocess, sys, tempfile, unittest
SCRIPT=pathlib.Path(__file__).with_name("score-asset-content-relevance.py")
spec=importlib.util.spec_from_file_location("score",SCRIPT);s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
class Tests(unittest.TestCase):
    def test_order_cross_language_and_balance(self):
        m=s.digest(b"fresh-controlled-manifest");ids=["C"+format(i,"012x") for i in range(11)]
        a=s.schedule(m,ids,"acoustic",s.ACOUSTIC);r=s.schedule(m,ids,"relevance",s.RELEVANCE)
        self.assertEqual(s.canonical_schedule(a,r),"470003D7929510365971DFA6C4232576FAD6D84205488FFD7401C632A100A2F3")
        for schedule,opts in ((a,s.ACOUSTIC),(r,s.RELEVANCE)):
            for token in opts:
                counts=[sum(order[k]==token for order in schedule.values()) for k in range(len(opts))]
                self.assertLessEqual(max(counts)-min(counts),1)
    def test_fixed_denominator(self):
        expect={"a":"INCLUDE","b":"EXCLUDE","c":"INCLUDE","d":"EXCLUDE","e":None}
        order={i:list(s.RELEVANCE) for i in expect}
        result=s.score(expect,{"a":"INCLUDE","b":"<INVALID>","c":"DEFER"},s.RELEVANCE,order,"DEFER")
        self.assertEqual(result["expectedCases"],5)
        self.assertEqual(result["scoredReferenceCases"],4)
        self.assertEqual(result["referenceUnresolved"],1)
        self.assertEqual(result["accuracy"],.25)
        self.assertEqual(result["balancedAccuracyAllClasses"],.25)
        self.assertEqual((result["invalid"],result["missing"],result["abstained"]),(1,1,1))
        self.assertEqual(result["constantChoiceAccuracy"]["INCLUDE"],.5)
    def test_frozen_receipts_and_partial_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)
            def save(name,obj,jsonl=False):
                b=(("\n".join(json.dumps(v,separators=(",",":")) for v in obj)+"\n") if jsonl else json.dumps(obj,separators=(",",":"))).encode()
                f=p/name;f.write_bytes(b);f.chmod(0o600);return str(f),s.digest(b)
            manifest=s.digest(b"controlled fresh panel")
            ids=["C"+format(i,"012x") for i in range(4)]
            fam={i:s.digest(("controlled family"+i).encode()) for i in ids}
            reference={"schema":"HB-ASSET-CONTENT-REFERENCE-2","manifestSha256":manifest,"cases":[
                {"caseId":i,"familySha256":fam[i],"acoustic":c,"relevance":r} for i,c,r in zip(ids,("SPEECH","MUSIC","EFFECT","AMBIENT"),("INCLUDE","EXCLUDE","INCLUDE","EXCLUDE"))]}
            files={"sealed":save("reference.json",reference)}
            dry=[{"caseId":i,"manifestSha256":manifest,"semanticSha256":s.digest(("semantic"+i).encode()),
                "measured":{"durationSeconds":1},"binding":{"originalSha256":s.digest(("original"+i).encode()),"selectedNativeSha256":s.digest(("selected"+i).encode())}} for i in ids]
            gate={"schema":"HB-INDEPENDENT-ASSET-FAMILY-GATE-2","manifestSha256":manifest,"sealedReferenceSha256":files["sealed"][1],
                "priorExposureMode":"independent-disjoint-origin","originEvidenceSha256":s.digest(b"controlled independent origin proof"),
                "priorFamilyInventorySha256":s.digest(b"[]"),"cases":[{"caseId":r["caseId"],"familySha256":fam[r["caseId"]],
                    "semanticSha256":r["semanticSha256"],**r["binding"]} for r in dry]}
            files["gate"]=save("gate.json",gate);files["dry"]=save("dry.jsonl",dry,True)
            a=s.schedule(manifest,ids,"acoustic",s.ACOUSTIC);r=s.schedule(manifest,ids,"relevance",s.RELEVANCE)
            def arm(native):
                common={"Schema":"HB-ASSET-CONTENT-RELEVANCE-RESULT-2","ManifestSha256":manifest,"ScheduleSha256":s.canonical_schedule(a,r),
                    "FamilyGate":{"GateSha256":files["gate"][1],"SealedReferenceSha256":files["sealed"][1],"UniqueFamilies":4,
                        "PriorExposureMode":gate["priorExposureMode"],"PriorFamilyInventorySha256":gate["priorFamilyInventorySha256"],"OriginEvidenceSha256":gate["originEvidenceSha256"]},
                    "ExpectedCases":4,"Exited":True,"Failure":"controlled interruption" if native else None,
                    "Arm":"Liquid native acoustic and relevance" if native else "Qwen metadata-only relevance",
                    "ArchiveSha256":"20BC773E5520FD593DF1CD7F51D9845F4B7E565296FBDA940DB739727358BA83",
                    "ModelSha256":"9A773289BD321ED879CD3A76545F6ACA506E403851A45FB315420AEE45625BE2" if native else "00FE7986FF5F6B463E62455821146049DB6F9313603938A70800D1FB69EF11A4",
                    "ProjectorSha256":"BD0FCE0670C96E405A753F996701DEE6568BC6A1318A80091D74FB58F7510D79" if native else None,"Rows":[]}
                for k,x in enumerate(dry[:3] if native else dry):
                    i=x["caseId"];ac=("SPEECH",None,"UNCERTAIN")[k] if native else None;rel=("INCLUDE",None,"DEFER")[k] if native else "EXCLUDE"
                    ap=a[i].index(ac) if ac else None;rp=r[i].index(rel) if rel else None
                    calls=[{"Phase":"acoustic","HasAudio":True,"Accepted":ac is not None,"Position":ap}] if native else []
                    calls.append({"Phase":"relevance","HasAudio":native,"Accepted":rel is not None,"Position":rp})
                    common["Rows"].append({"CaseId":i,"SemanticSha256":x["semanticSha256"],"Measured":x["measured"],"Binding":x["binding"],
                        "AcousticOrder":a[i],"RelevanceOrder":r[i],"Acoustic":ac,"AcousticPosition":ap,
                        "AcousticStatus":("complete" if ac else "invalid-final") if native else "not-applicable-no-waveform",
                        "Relevance":rel,"RelevancePosition":rp,"RelevanceStatus":"complete" if rel else "invalid-final","Requests":calls})
                return common
            native=arm(True);metadata=arm(False)
            files["native"]=save("native.json",native);files["metadata"]=save("metadata.json",metadata)
            def invoke(files):
                cmd=[sys.executable,str(SCRIPT)]
                for k,(f,h) in files.items():cmd+=["--"+k,f,"--"+k+"-sha",h]
                return subprocess.run(cmd,capture_output=True,text=True)
            actual=invoke(files);self.assertEqual(actual.returncode,0,actual.stderr)
            output=json.loads(actual.stdout);self.assertFalse(output["comparisonComplete"])
            first,second=output["arms"]
            self.assertEqual(first["relevance"]["balancedAccuracyAllClasses"],.25)
            self.assertEqual(first["acoustic"]["balancedAccuracyAllClasses"],.25)
            self.assertEqual(first["relevance"]["missing"],1)
            self.assertEqual(second["relevance"]["balancedAccuracyAllClasses"],.5)
            self.assertEqual(second["acoustic"],"not-applicable-no-waveform")
            self.assertTrue(all(i not in actual.stdout for i in ids))
            # A wrong modality/position must fail before opening sealed truth.
            metadata["Rows"][0]["Requests"][0]["HasAudio"]=True
            files["metadata"]=save("metadata-bad.json",metadata)
            files["sealed"]=(str(p/"not-opened.json"),files["sealed"][1])
            bad=invoke(files)
            self.assertNotEqual(bad.returncode,0)
            self.assertIn("modality/phase mismatch",bad.stderr)
if __name__=="__main__":unittest.main()
