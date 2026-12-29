import json
V = [("arab",     [("eg","Egypt"),("sa","Saudi Arabia"),("iq","Iraq"),("jo","Jordan")], 0),
     ("europe",   [("de","Germany"),("it","Italy"),("nl","Netherlands"),("pt","Portugal")], 3),
     ("americas", [("br","Brazil"),("ar","Argentina"),("mx","Mexico"),("ca","Canada")], 1),
     ("asia",     [("jp","Japan"),("kr","South Korea"),("cn","China"),("in","India")], 0),
     ("africa",   [("sn","Senegal"),("ng","Nigeria"),("gh","Ghana"),("za","South Africa")], 2),
     ("world",    [("tr","Turkey"),("gb","United Kingdom"),("qa","Qatar"),("se","Sweden")], 2)]
COL = ["#2ee67a", "#4a8cff", "#ffc93c", "#ff4d8d"]
for i, (name, players, w) in enumerate(V, 1):
    json.dump(dict(players=[dict(flag=f"flags/{c}.png", color=COL[k]) for k, (c, _) in enumerate(players)],
                   outro_title=f"WINNER: {players[w][1].upper()}", winner=w, seed=i*1000,
                   min_s=40, max_s=53, out=f"{i}-{name}.mp4"), open(f"{i}-{name}.json", "w"), indent=1)
