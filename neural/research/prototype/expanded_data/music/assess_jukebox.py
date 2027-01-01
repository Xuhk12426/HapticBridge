import json, collections, re
from pathlib import Path
r=[json.loads(l) for l in open('jukebox_metadata.jsonl')]
# Conservatively retain recorded excerpts of identifiable historical classical
# works only. Every named composer here died by 1907 (Waldteufel died 1915).
# Exclude unidentified arrangements, lyricists, librettists and medleys.
patterns={
'Wagner, Richard':r"Pilgrims' chorus|Rienzi overture|Bridal chorus|Tannhauser (?:overture|march)|Processional of knights of the Holy Grail|Bridal march",
'Mendelssohn-Bartholdy, Felix':r"Spring song|On the sea|Sorrow|Consolation|Mendelssohn's wedding march|Rondo capriccioso|The hunter's farewell",
'Rossini, Gioacchino':r"William Tell(?: overture| : Ballet music)|Semiramide : Overture|Tancredi overture",
'Strauss, Johann':r"Southern roses waltz|Blue Danube waltz|Wiener Blut waltz|Artist's life waltz",
'Verdi, Giuseppe':r"Miserere|Home to our mountains",
'Handel, George Frideric':r"Largo",
'Suppé, Franz von':r"Poet and peasant overture|Marcha de los demonios|Boccaccio march|Tantalusqualen overture|Jolly robbers overture|Morning, noon and night in Vienna : Overture",
'Tchaikovsky, Peter Ilich':r"Chant sans paroles|Overture miniature|Marche slave \(Coronation march\)|1812 overture|Symphonie no. 6, Pathetique|Marche miniature",
'Schubert, Franz':r"Rosamunde overture|Serenade|Musical moments",
'Beethoven, Ludwig van':r"Adagio from Fourth symphony|Leonore overture, no. 3",
'Liszt, Franz':r"Rhapsodie Hongroise no. 2 in C-sharp minor|Rhapsodie hongroise no. 2|Hungarian rhapsody no. 9 : Finale|Hungarian rhapsody no. 12|Hungarian rhapsody, no. 2|Hungarian rhapsody , no. 2|A dream of love",
'Gounod, Charles':r"Waltz from Faust|Soldiers' chorus|Waltz from Kermesse scene|Fruhlingslied|Marche Romaine",
'Dvořák, Antonín':r"Humoresque",
'Mozart, Wolfgang Amadeus':r"Magic flute(?: : Overture| overture)",
'Chopin, Frédéric':r"Chopin's funeral march|Nocturne in E flat|Marche funebre",
'Offenbach, Jacques':r"Melody from 'La belle Helene'|Barcarolle|Tales of Hoffmann : Barcarolle",
'Rubinstein, Anton':r"Romance|Es blinkt der Tau|Toreador et Andalouse",
'Brahms, Johannes':r"Hungarian dance no. 5|Waltzes 1, 2, and 9|Cradle song",
'Schumann, Robert':r"Traumerei",
'Meyerbeer, Giacomo':r"Fackeltanz|Coronation march",
'Wallace, William Vincent':r"Scenes that are brightest",
'Weber, Carl Maria von':r"Prayer from Freischutz|Andante e rondo",
'Godard, Benjamin':r"Berceuse",
'Gottschalk, Louis Moreau':r"The dying poet",
'Grieg, Edvard':r"Danse caprice : Op. 28, no. 3",
'Waldteufel, Emil':r"Love's confession waltz|Tres jolie waltz|Les patineurs waltz|Frolics polka|La cinquantaine polka",
'Kreutzer, Conradin':r"The chapel",
'Rosas, Juventino':r"Sobre las olas",
'Benedict, Julius':r"Spring greetings",
}
z=[]
for x in r:
 if x.get('Audio_type')!='Instrumental' or not {'Classical','Classical music'}.intersection(x.get('Genre',[])):continue
 c=[k['Name'] for k in x.get('Contributors',[]) if k['Role']=='Composer']
 if len(c)!=1 or c[0] not in patterns or not re.fullmatch(patterns[c[0]],x['Title'],re.I):continue
 if any(any(y in k['Role'].lower() for y in ('arranger','lyric','librett','translator')) for k in x['Contributors']):continue
 if not (x['Date'] and x['Date'][:4].isdigit() and 1900<=int(x['Date'][:4])<=1922):continue
 z.append(x)
print('eligible', len(z))
par=list(range(len(z)))
def find(i):
 while par[i]!=i:par[i]=par[par[i]];i=par[i]
 return i
def join(i,j):
 par[find(i)]=find(j)
seen={}
for i,x in enumerate(z):
 for k in x['Contributors']:
  if k['Name'] in seen:join(i,seen[k['Name']])
  else:seen[k['Name']]=i
co=collections.defaultdict(list)
for i,x in enumerate(z):co[find(i)].append(x)
for g in sorted(co.values(),key=len,reverse=True):
 print(len(g), len({k['Name'] for x in g for k in x['Contributors']}), sorted({k['Name'] for x in g for k in x['Contributors'] if k['Role']=='Composer'}))
