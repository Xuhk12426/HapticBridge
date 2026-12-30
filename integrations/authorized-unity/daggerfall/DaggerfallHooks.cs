// Exact developer-owned MIT Daggerfall Unity 1.1.1 integration.
// Original free game asset archive remains private. Only original physical
// footstep callsites are authored; other sound IDs remain unknown.
using System;
using System.Collections;
using System.Text.RegularExpressions;
using UnityEngine;
using DaggerfallWorkshop;
using DaggerfallWorkshop.Game;
using DaggerfallWorkshop.Game.Utility;
using DaggerfallWorkshop.Game.UserInterfaceWindows;
using HapticBridge.AuthorizedUnity;
using HapticBridge.AuthorizedLegacy;

public static class DaggerfallHooks
{
    static UnityClipFeed feed;
    static bool testScheduled, testPlaying;
    static AudioListener listener;
    static float startedAt;
    static readonly Regex soundIdentity=new Regex(@"^DaggerfallClip \[Index=([0-9]+), ID=([0-9]+)\]$");
    public static void Started(StartGameBehaviour owner)
    {
        if(string.IsNullOrEmpty(Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED")))return;
        if(feed==null){
            var go=new GameObject("HapticBridge authorized Daggerfall effects");
            UnityEngine.Object.DontDestroyOnLoad(go);
            feed=go.AddComponent<UnityClipFeed>();
        }
        int seconds;
        if(!testScheduled&&int.TryParse(Environment.GetEnvironmentVariable("HB_DFU_GAMEPLAY_SECONDS"),out seconds)&&seconds>=10&&seconds<=90){
            testScheduled=true;feed.StartCoroutine(Exercise(owner,seconds));
        }
    }
    public static void OneShot(AudioSource source,AudioClip clip)
    {
        source.PlayOneShot(clip);
        TryCapture(source,clip,1f,false);
    }
    public static void Footstep(AudioSource source,AudioClip clip,float gain)
    {
        source.PlayOneShot(clip,gain);
        TryCapture(source,clip,gain,true);
    }
    static void TryCapture(AudioSource source,AudioClip clip,float gain,bool footstep)
    {
        // The observation path is auxiliary. Never let a haptic export
        // failure interrupt the original successful audio call.
        try{Capture(source,clip,gain,footstep);}
        catch(Exception e){if(testScheduled)Debug.LogWarning("HB DFU observation rejected: "+e.Message);}
    }
    static void Capture(AudioSource source,AudioClip clip,float gain,bool footstep)
    {
        if(feed==null||source==null||clip==null)return;
        // SoundReader labels exact original BSA record identity. This excludes
        // MIDI song streams and arbitrary clip names, without guessing classes.
        var matched=soundIdentity.Match(clip.name);
        int idx;uint id;
        if(!matched.Success||!int.TryParse(matched.Groups[1].Value,out idx)||!uint.TryParse(matched.Groups[2].Value,out id))return;
        string name=Enum.IsDefined(typeof(SoundClips),idx)?((SoundClips)idx).ToString():"Daggerfall sound "+idx;
        if(listener==null||!listener.isActiveAndEnabled)listener=UnityEngine.Object.FindObjectOfType<AudioListener>();
        bool accepted=feed.BeginOwned(source,clip,listener==null?null:listener.transform,
            (footstep?"dfu.footstep.":"dfu.sound.")+id,footstep?PhysicalEffect.Impact:PhysicalEffect.Unknown,name,gain);
        if(testScheduled)Debug.Log("HB actual DFU sound "+name+" id="+id+" gain="+gain+" footstep="+footstep+" accepted="+accepted);
    }
    static IEnumerator Exercise(StartGameBehaviour owner,int seconds)
    {
        float waitUntil=Time.realtimeSinceStartup+40;
        while((DaggerfallUnity.Instance==null||!DaggerfallUnity.Instance.IsReady||GameManager.Instance==null||!GameManager.Instance.IsReady)
            &&Time.realtimeSinceStartup<waitUntil)yield return new WaitForSecondsRealtime(.25f);
        if(owner==null||!DaggerfallUnity.Instance.IsReady||!GameManager.Instance.IsReady)yield break;
        // Original released game's documented default-character start path.
        // No synthetic audio, fake events or simulated renderer input.
        Debug.Log("HB invoking original DFU NewCharacter");
        owner.StartMethod=StartGameBehaviour.StartMethods.NewCharacter;
        waitUntil=Time.realtimeSinceStartup+45;
        while((!GameManager.Instance.IsPlayingGame()||GameManager.IsGamePaused)&&Time.realtimeSinceStartup<waitUntil)
            yield return new WaitForSecondsRealtime(.25f);
        if(!GameManager.Instance.IsPlayingGame()||GameManager.IsGamePaused)yield break;
        startedAt=Time.realtimeSinceStartup;testPlaying=true;
        Debug.Log("HB original DFU gameplay started");
        float finish=Time.realtimeSinceStartup+seconds;
        while(Time.realtimeSinceStartup<finish)
        {
            // The original game may open an informational tutorial overlay.
            // Use the same parent-panel click action as an ordinary user,
            // only for click-to-close messages without a default choice.
            if(DaggerfallUI.UIManager.TopWindow is DaggerfallMessageBox box&&box.ClickAnywhereToClose&&box.GetDefaultButton()==null)
            {
                Debug.Log("HB original click-through tutorial action");
                box.ParentPanel.TriggerMouseClick();
            }
            yield return new WaitForSecondsRealtime(.5f);
        }
        testPlaying=false;
        Debug.Log("HB original DFU gameplay completed");
        Application.Quit();
    }
    public static void TestInput(InputManager owner)
    {
        if(!testPlaying||Environment.GetEnvironmentVariable("HB_DFU_TEST_INPUT")!="1"||GameManager.IsGamePaused)return;
        float t=Time.realtimeSinceStartup-startedAt;
        int segment=(int)(t/3)%4;
        // Same public action/force methods used by FindKeyboardActions.
        // Normal game input remains untouched when the test opt-in is absent.
        switch(segment)
        {
            case 0:owner.AddAction(InputManager.Actions.MoveForwards);owner.ApplyVerticalForce(1);break;
            case 1:owner.AddAction(InputManager.Actions.MoveRight);owner.ApplyHorizontalForce(1);break;
            case 2:owner.AddAction(InputManager.Actions.MoveBackwards);owner.ApplyVerticalForce(-1);break;
            case 3:owner.AddAction(InputManager.Actions.MoveLeft);owner.ApplyHorizontalForce(-1);break;
        }
    }
}
