// Authorized developer source for Plantasia v1.11 / Unity 2018.1.
// Called only by the original AudioManager's successful SFX playback path.
// Background music is never observed. The opt-in qualification coroutine
// invokes ordinary enabled game actions, not synthetic sound events.
using System;
using System.Collections;
using UnityEngine;
using HapticBridge.AuthorizedUnity;
using HapticBridge.AuthorizedLegacy;

public static class PlantasiaHooks
{
    static UnityClipFeed feed;
    static bool scheduled;
    public static void Started(AudioManager owner)
    {
        if(string.IsNullOrEmpty(Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED")))return;
        if(feed==null){
            var go=new GameObject("HapticBridge authorized source effects");
            UnityEngine.Object.DontDestroyOnLoad(go);
            feed=go.AddComponent<UnityClipFeed>();
        }
        int seconds;
        if(!scheduled&&int.TryParse(Environment.GetEnvironmentVariable("HB_PLANTASIA_GAMEPLAY_SECONDS"),out seconds)&&seconds>=5&&seconds<=90){
            scheduled=true;feed.StartCoroutine(Exercise(seconds));
        }
    }
    public static void Played(AudioSource source,AudioClip clip,string name,float sourceStartTime)
    {
        if(feed==null||source==null||clip==null||string.IsNullOrEmpty(name)||sourceStartTime!=0f)return;
        // Explicit game-authored semantic names corroborated by Plant/Seed
        // and Flipable source calls. Other SFX are discovered without a
        // preclassified category; music has a different original path.
        string key=name.ToLowerInvariant();
        var effect=key.StartsWith("drop")||key.StartsWith("pop")||key.StartsWith("collectseed")||key=="flip"
            ?PhysicalEffect.Impact:PhysicalEffect.Unknown;
        if(key.Length>48)return;
        foreach(char c in key)if(!((c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||c=='-'))return;
        var listener=UnityEngine.Object.FindObjectOfType<AudioListener>();
        bool accepted=feed.BeginOwned(source,clip,listener==null?null:listener.transform,"plantasia."+key,effect,name);
        Debug.Log("HB actual Plantasia SFX "+name+" accepted="+accepted+" authored spatial blend="+source.spatialBlend);
    }
    static IEnumerator Exercise(int seconds)
    {
        float until=Time.realtimeSinceStartup+seconds;
        bool planted=false,flipped=false;
        yield return new WaitForSecondsRealtime(2);
        while(Time.realtimeSinceStartup<until){
            var manager=GameManager.Instance;
            var tutorial=TutorialManager.Instance;
            if(manager!=null&&manager.Universe!=null&&manager.CurrentPlanetoid!=null){
                var p=manager.CurrentPlanetoid;
                if(!planted&&tutorial!=null&&tutorial.CurrentStage==TutorialStages.NewGame&&tutorial.FirstPlant==null&&
                    p.IsHomePlanetoid&&p.PlantCount==0&&p.isActiveAndEnabled&&!p.IsPaused){
                    Debug.Log("HB invoking original SpawnFirstPlant gameplay action");
                    tutorial.SpawnFirstPlant();
                    planted=tutorial.FirstPlant!=null;
                }
                if(!flipped&&p.Flipable!=null&&p.Flipable.isActiveAndEnabled&&!p.Flipable.IsFlipping&&!p.IsPaused){
                    Debug.Log("HB invoking original enabled planetoid Flip gameplay action");
                    p.Flipable.Flip(true);flipped=true;
                }
            }
            yield return new WaitForSecondsRealtime(1);
        }
        Debug.Log("HB Plantasia original gameplay qualification ended: planted="+planted+" flipped="+flipped);
        Application.Quit();
    }
}
