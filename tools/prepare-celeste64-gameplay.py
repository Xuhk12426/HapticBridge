#!/usr/bin/env python3
"""Prepare a clean, pinned, private Celeste 64 source checkout for a genuine
FMOD gameplay test. Deliberately no downloads/install into a retail game.
The soundtrack bank should be omitted during sparse checkout.
"""
import argparse
import shutil
import subprocess
import xml.sax.saxutils as xml
from pathlib import Path

PIN='bfc7a3ba6f35d25bd11b4c4bad749398f70034e2'
REPO=Path(__file__).resolve().parents[1]

def prepare(game):
    def git(*args):
        return subprocess.check_output(['git','-C',str(game),*args],text=True).strip()
    if git('rev-parse','HEAD')!=PIN or git('status','--porcelain'):
        raise ValueError('require a clean, dedicated v1.1.1 checkout at the pinned commit')
    if (game/'Content/Audio/music.bank').exists():
        raise ValueError('omit music.bank from this private test checkout')
    planned={}
    def edit(path,changes):
        file=game/path
        s=file.read_text(encoding='utf-8-sig')
        for before,after in changes:
            if s.count(before)!=1:raise ValueError(f'anchor changed: {path}: {before[:80]}')
            s=s.replace(before,after,1)
        planned[file]=s
    init='''private static FMOD.Studio.System system;
    private static HapticBridge.Integrations.FmodStudioFeed? hb;
    private static void HapticFailure(Exception e)
    {
        Log.Warning("HapticBridge feed disabled: " + e.Message);
        try { hb?.Dispose(); } catch {} hb=null;
    }
    internal static void HapticStart(EventInstance instance)
    { try { hb?.Started(instance, system); } catch(Exception e) { HapticFailure(e); } }
    private static (string, HapticBridge.Core.Spatial.Sound)? HapticCategory(string path)
    {
        var kind = HapticBridge.Core.Spatial.Sound.Impact;
        return path switch {
            Sfx.sfx_footstep_general => ("player.footstep", kind),
            Sfx.sfx_jump => ("player.jump", kind),
            Sfx.sfx_land => ("player.land", kind),
            Sfx.sfx_dash_red or Sfx.sfx_dash_pink => ("player.dash", kind),
            Sfx.sfx_springboard => ("spring", kind),
            Sfx.sfx_fallingblock_land => ("fallingblock.land", kind),
            Sfx.sfx_zipmover_loop => ("zipmover", HapticBridge.Core.Spatial.Sound.Engine),
            _ => null
        };
    }'''
    edit('Source/Audio/Audio.cs',[
      ('private static FMOD.Studio.System system;',init),
      ('// Initialize FMOD','''var testAudio = Environment.GetEnvironmentVariable("HB_CLOUD_AUDIO");
        if (testAudio == "1" || testAudio == "wav")
        { var result = core.setOutput(testAudio == "wav" ? FMOD.OUTPUTTYPE.WAVWRITER : FMOD.OUTPUTTYPE.NOSOUND); if (result != FMOD.RESULT.OK) throw new Exception("FMOD cloud output " + result); }
        // Initialize FMOD'''),
      ('App.Register<Module>();','''var log = Environment.GetEnvironmentVariable("HB_EVENT_FEED");
        if (!string.IsNullOrWhiteSpace(log)) { try { hb = new(log, HapticCategory); } catch(Exception e) { HapticFailure(e); } }
        App.Register<Module>();'''),
      ('var result = system.setListenerAttributes(0, attr);\n\t\tCheck(result);','''var result = system.setListenerAttributes(0, attr);
        Check(result);
        if(hb != null) { var r = -camera.Left; hb.SetListenerRight(new System.Numerics.Vector3(r.X,r.Y,r.Z)); }'''),
      ('system.update();','system.update();\n        try { hb?.Tick(system); } catch(Exception e) { HapticFailure(e); }'),
      ('private static void Shutdown()\n\t{','''private static void Shutdown()
    {
        if(hb != null) { try { hb.Dispose(); } catch(Exception e) { Log.Warning("HapticBridge feed shutdown: " + e.Message); } Console.WriteLine($"HB meter reads={hb.MeterReads} unavailable={hb.MeterUnavailable} spectral={hb.SpectrumReads} spectralUnavailable={hb.SpectrumUnavailable} unobserved={hb.UnobservedStarts} unspectral={hb.VoicesWithoutSpectrum} untracked={hb.UntrackedStarts} dropped={hb.Dropped}"); hb=null; }''')])
    edit('Source/Audio/AudioHandle.cs', [('Audio.Check(instance.start());','{ var result = instance.start(); Audio.Check(result); if(result == FMOD.RESULT.OK) Audio.HapticStart(instance); }')])
    edit('Source/Scenes/Startup.cs',[('//Assets.Levels[0].Enter(new AngledWipe());','if (Environment.GetEnvironmentVariable("HB_GAMEPLAY_TEST") == "1") { Assets.Levels[0].Enter(new AngledWipe()); return; }')])
    edit('Source/Game.cs',[('if (!pausing)\n\t\t\t\tscene.Update();','if (!pausing) { scene.Update(); if(scene is World world && Environment.GetEnvironmentVariable("HB_GAMEPLAY_TEST") == "1") HapticGameplayInput.Tick(world); }')])
    project=xml.escape(str(REPO/'src/HapticBridge.Core/HapticBridge.Core.csproj'),{'"':'&quot;'})
    edit('Celeste64.csproj',[('<TargetFramework>net8.0</TargetFramework>','<TargetFramework>net10.0</TargetFramework>'),('</Project>',f'  <ItemGroup><ProjectReference Include="{project}" /><None Update="hapticbridge.effects.json" CopyToOutputDirectory="PreserveNewest" /></ItemGroup>\n</Project>')])
    sources=REPO/'integrations/authorized-managed'
    copies=[(REPO/'integrations/game-descriptors/celeste64.json',game/'hapticbridge.effects.json'),(sources/'FmodStudioFeed.cs',game/'Source/Audio/FmodStudioFeed.cs'),(sources/'Celeste64GameplayInput.cs',game/'Source/HapticGameplayInput.cs')]
    if any(dest.exists() for _,dest in copies):raise ValueError('existing adapter/test files; use a fresh source checkout')
    for file,content in planned.items():file.write_text(content,encoding='utf-8')
    for src,dst in copies:shutil.copyfile(src,dst)
    print('Prepared dedicated game source; remove the private checkout to reverse.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('game',type=Path)
    prepare(p.parse_args().game.resolve())
