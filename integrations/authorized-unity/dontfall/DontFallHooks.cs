// Authorized developer-source integration for Don't Fall v1.1, MIT game code.
// Called only by its existing successful PlaySoundByIndex/SoundObject path.
// No arbitrary process hook, no Unity binary modifications, no music/UI.
using System;
using System.Collections;
using UnityEngine;
using UnityEngine.SceneManagement;
using HapticBridge.AuthorizedLegacy;
using HapticBridge.AuthorizedUnity;

public static class DontFallHooks
{
    static UnityClipFeed feed;
    static bool scheduled;static InputHandler input;static float gameStart;
    public static void Started(MonoBehaviour owner)
    {
        if(string.IsNullOrEmpty(Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED")))return;
        if(feed==null)
        {
            var go=new GameObject("HapticBridge authorized game effects");
            UnityEngine.Object.DontDestroyOnLoad(go);
            feed=go.AddComponent<UnityClipFeed>();
        }
        int seconds;
        // Explicit qualification only: exercise the actual game's menu and
        // native gameplay physics, not synthetic playback or fake events.
        if(!scheduled&&int.TryParse(Environment.GetEnvironmentVariable("HB_UNITY_GAMEPLAY_SECONDS"),out seconds)&&seconds>=5&&seconds<=90)
        {scheduled=true;feed.StartCoroutine(PlayActualGame(seconds));}
    }
    static IEnumerator PlayActualGame(int seconds)
    {
        yield return new WaitForSecondsRealtime(1);
        var menu=UnityEngine.Object.FindObjectOfType<MainMenu>();
        if(menu==null){Debug.LogError("HB actual game menu unavailable");yield break;}
        int seed;if(int.TryParse(Environment.GetEnvironmentVariable("HB_UNITY_TEST_SEED"),out seed))UnityEngine.Random.InitState(seed);
        Debug.Log("HB original game menu PlayGame seed="+seed);
        gameStart=Time.realtimeSinceStartup;menu.PlayGame();
        yield return new WaitForSecondsRealtime(seconds);
        Debug.Log("HB original gameplay finished");
        UnityEngine.Application.Quit();
    }
    // Qualification input replaces only the game's original axis reads.
    // In normal play always use Unity's real input without intervention.
    public static float TestAxis(string axis)
    {
        if(!scheduled||Environment.GetEnvironmentVariable("HB_UNITY_TEST_INPUT")!="1")return UnityEngine.Input.GetAxis(axis);
        if(input==null)input=UnityEngine.Object.FindObjectOfType<InputHandler>();
        if(input==null||input.FocalPoint==null)return 0;
        Vector3 position=input.transform.position;position.y=0;
        if(input.transform.position.y<-1)return 0;
        float elapsed=Time.realtimeSinceStartup-gameStart;
        Vector3 target=new Vector3(3*Mathf.Sin(elapsed*.45f),0,3*Mathf.Cos(elapsed*.45f));
        Vector3 desired=target-position,forward=input.FocalPoint.transform.forward;forward.y=0;
        if(desired.sqrMagnitude<.1f)return 0;
        float angle=Vector3.SignedAngle(forward,desired,Vector3.up);
        if(axis=="Horizontal")return Mathf.Clamp(angle/45f,-1,1);
        if(axis=="Vertical")return Mathf.Abs(angle)<45?Mathf.Min(.4f,desired.magnitude*.15f):0;
        return UnityEngine.Input.GetAxis(axis);
    }
    public static void Played(SoundObject sound,int index,Vector3 position)
    {
        if(feed==null||sound==null)return;
        string id=null;
        switch(index){
            case 2:id="ball.contact";break;
            case 3:id="ball.powered.contact";break;
            case 4:id="potion.collect";break;
            case 5:id="powerup.collect";break;
            default:if(index<0)return;break;
        }
        var listener=UnityEngine.Object.FindObjectOfType<AudioListener>();
        if(listener==null)return;
        bool accepted=id==null?feed.BeginDiscovered(sound.source,sound.clip,listener.transform,position,"unity.clip."+index):
            feed.Begin(sound.source,sound.clip,listener.transform,position,id,PhysicalEffect.Impact);
        Debug.Log("HB actual gameplay effect "+(id??("unknown "+index))+" "+position+" / clip="+sound.clip.name+" "+sound.clip.loadType+" "+sound.clip.loadState+"; source="+sound.source.isPlaying+"; DSP="+AudioSettings.dspTime+"; accepted="+accepted);
    }
}
