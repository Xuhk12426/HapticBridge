#!/usr/bin/env python3
"""Controlled software-only provisioning test. Never launches the ELF fixture or any game."""
import argparse,copy,importlib.util,json,os,pathlib,shutil,tempfile

modulePath=pathlib.Path(__file__).resolve().parents[2]/'integrations/runtime-openal/private_app_local_stage.py'
spec=importlib.util.spec_from_file_location('private_stage',modulePath);stage=importlib.util.module_from_spec(spec);spec.loader.exec_module(stage)

def reject(action,label):
    try:action()
    except (ValueError,OSError,KeyError,RuntimeError):return
    raise AssertionError('accepted: '+label)

def main():
    p=argparse.ArgumentParser();p.add_argument('--stock',required=True,type=pathlib.Path);p.add_argument('--reference',required=True,type=pathlib.Path);p.add_argument('--fixture',required=True,type=pathlib.Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='hb-private-software-fixture-') as tmp:
        root=pathlib.Path(tmp);source=root/'source';source.mkdir(0o700);game=source/'game';game.mkdir(0o700);receipts=root/'receipts';receipts.mkdir(0o700)
        # Real ELF bytes; this is NOT an actual game install or approved adapter.
        shutil.copy2(a.fixture,game/'Fixture');shutil.copy2(a.stock,game/'soft_oal.so');(source/'icon.png').write_bytes(b'controlled decoration');(source/'.DirIcon').symlink_to('icon.png')
        (game/'settings-example.txt').write_bytes(b'synthetic immutable distro file');omissions={'.DirIcon':'icon.png'};original=stage.inventory(source,omissions)
        runtime=next(x for x in original if x['path']=='game/soft_oal.so');reference=stage.read_regular(a.reference.resolve().parent,a.reference.resolve().name)
        # Active pin exists only inside this controlled test's injected data,
        # never in the CLI catalog or approval of the real observer candidate.
        entry=dict(id='controlled-software-fixture-only',version='fixture',executable='game/Fixture',runtime='game/soft_oal.so',sourceTreeSha256=stage.tree_hash(original),
                   stockRuntimeSha256=runtime['sha256'],stockRuntimeSize=runtime['size'],stockRuntimeMode=runtime['mode'],approvedCandidateSha256=reference['sha256'],omissions=omissions)
        cat=[entry];dst=receipts/'private-copy';args=(source,game/'Fixture',a.reference,dst,cat)
        reject(lambda:stage.stage(*args,False),'missing user authorization');inactive=[dict(entry,approvedCandidateSha256=None)];reject(lambda:stage.stage(source,game/'Fixture',a.reference,dst,inactive,True),'inactive pin')
        reject(lambda:stage.stage(source,game/'Fixture',a.stock,dst,cat,True),'wrong candidate hash');assert not dst.exists()
        # Existing destination is never overwritten, and an ancestry collision is rejected.
        dst.mkdir(0o700);(dst/'keep').write_bytes(b'unrelated');reject(lambda:stage.stage(*args,True),'destination collision');assert (dst/'keep').read_bytes()==b'unrelated';(dst/'keep').unlink();dst.rmdir()
        reject(lambda:stage.stage(source,game/'Fixture',a.reference,source/'inside',cat,True),'destination within source')
        (source/'extra').write_bytes(b'unknown');reject(lambda:stage.stage(*args,True),'unknown distribution/mutable data');(source/'extra').unlink()
        outside=root/'outside';outside.write_bytes(b'unrelated');(source/'unknown-link').symlink_to(outside);reject(lambda:stage.stage(*args,True),'unexpected symlink');(source/'unknown-link').unlink();assert outside.read_bytes()==b'unrelated'
        os.link(source/'icon.png',source/'hardlink');reject(lambda:stage.stage(*args,True),'hardlink alias');(source/'hardlink').unlink()
        (source/'.DirIcon').unlink();(source/'.DirIcon').symlink_to('game/Fixture');reject(lambda:stage.stage(*args,True),'changed decoration link');(source/'.DirIcon').unlink();(source/'.DirIcon').symlink_to('icon.png')
        receipt=stage.stage(*args,True);assert stage.verify_staged(dst,cat)==receipt and receipt['activationAllowed'] is False and receipt['researchOnly'] is True
        assert not (dst/'game/.DirIcon').exists() and (source/'.DirIcon').is_symlink() and stage.inventory(source,omissions)==original
        assert stage.read_regular(dst/'game','game/soft_oal.so')['sha256']==reference['sha256']
        saved=(dst/'receipt.json').read_bytes();tamper=dict(receipt,activationAllowed=True);(dst/'receipt.json').write_bytes(stage.json_bytes(tamper));reject(lambda:stage.purge(dst,cat,True),'tampered receipt');assert dst.exists();(dst/'receipt.json').write_bytes(saved)
        changed=dst/'game/game/settings-example.txt';data=changed.read_bytes();changed.write_bytes(b'changed staged file');reject(lambda:stage.purge(dst,cat,True),'tampered staged bytes');assert changed.exists();changed.write_bytes(data)
        (dst/'game/unknown-link').symlink_to(outside);reject(lambda:stage.purge(dst,cat,True),'tampered staged link');assert outside.read_bytes()==b'unrelated';(dst/'game/unknown-link').unlink()
        reject(lambda:stage.purge(dst,cat,False),'purge without consent');stage.purge(dst,cat,True);assert not dst.exists() and stage.inventory(source,omissions)==original
        assert outside.read_bytes()==b'unrelated';print('PASS controlled real-ELF software fixture: exact private stage/atomic no-clobber, inactive pin, scope/authorization/hash/link/collision rejection, immutable original and tamper-safe owned purge. No launch or game qualification.')
if __name__=='__main__':main()
