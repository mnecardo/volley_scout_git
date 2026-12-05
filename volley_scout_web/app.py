from flask import Flask, render_template, request, jsonify
import json, os
from datetime import datetime

app = Flask(__name__)
BASE = os.path.dirname(os.path.abspath(__file__))
TEAM_FILE = os.path.join(BASE, 'team.json')
DATA_DIR = os.path.join(BASE, 'data')

state = {
    'set': 1, 'home': 0, 'away': 0, 'events': [], 'set_scores': [],
    'court': {}, 'bench': [], 'selected_zone': 'Z1'
}

def load_team():
    with open(TEAM_FILE, encoding='utf-8') as f:
        return json.load(f)

def reset_lineup():
    team = load_team()
    players = team['players']
    by_number = {str(p['number']): p for p in players}
    state['court'] = {z: by_number[str(n)] for z, n in team['starting_lineup'].items()}
    starters = {str(n) for n in team['starting_lineup'].values()}
    state['bench'] = [p for p in players if str(p['number']) not in starters]

reset_lineup()

@app.get('/')
def index(): return render_template('index.html', team=load_team())

@app.get('/api/state')
def get_state(): return jsonify(state)

@app.post('/api/action')
def action():
    d=request.json; before=[state['home'],state['away']]
    outcome=d['outcome']; fundamental=d['fundamental']; zone=d['zone']; player=state['court'][zone]
    if outcome=='Punto': state['home']+=1
    else: state['away']+=1
    state['events'].append({'before':before,'set':state['set'],'kind':'player','zone':zone,'player':player,'outcome':outcome,'fundamental':fundamental})
    return jsonify(state)

@app.post('/api/opponent')
def opponent():
    d=request.json; before=[state['home'],state['away']]
    if d['type']=='point': state['away']+=1; label='Punto avversari'
    else: state['home']+=1; label='Errore avversari'
    state['events'].append({'before':before,'set':state['set'],'kind':'opponent','label':label})
    return jsonify(state)

@app.post('/api/rotate')
def rotate():
    before={z:p for z,p in state['court'].items()}
    # Rotazione: Z1->Z6->Z5->Z4->Z3->Z2->Z1
    chain=['Z1','Z6','Z5','Z4','Z3','Z2']
    state['court']={chain[(i+1)%6]:before[z] for i,z in enumerate(chain)}
    state['events'].append({'set':state['set'],'kind':'rotation','before_court':before})
    return jsonify(state)

@app.post('/api/substitution')
def substitution():
    d=request.json; zone=d['zone']; bench_number=int(d['bench_number'])
    incoming=next((p for p in state['bench'] if p['number']==bench_number),None)
    if not incoming: return jsonify({'error':'Giocatore non disponibile in panchina'}),400
    outgoing=state['court'][zone]
    before_court={z:p for z,p in state['court'].items()}; before_bench=list(state['bench'])
    state['court'][zone]=incoming
    state['bench']=[p for p in state['bench'] if p['number']!=bench_number]+[outgoing]
    state['events'].append({'set':state['set'],'kind':'substitution','zone':zone,'in':incoming,'out':outgoing,'before_court':before_court,'before_bench':before_bench})
    return jsonify(state)

@app.post('/api/undo')
def undo():
    if not state['events']: return jsonify(state)
    e=state['events'].pop()
    if 'before' in e: state['home'],state['away']=e['before']
    if e['kind']=='rotation': state['court']=e['before_court']
    if e['kind']=='substitution': state['court']=e['before_court']; state['bench']=e['before_bench']
    return jsonify(state)

@app.post('/api/close-set')
def close_set():
    state['set_scores'].append([state['home'],state['away']]); state['set']+=1; state['home']=state['away']=0
    return jsonify(state)

@app.get('/report')
def report():
    stats={}
    for e in state['events']:
        if e.get('kind')!='player': continue
        p=e['player']; key=f"#{p['number']} {p['name']}"
        stats.setdefault(key,{})
        sk=f"Set {e['set']}"; stats[key].setdefault(sk,{f: {'Punto':0,'Errore':0} for f in ['Battuta','Attacco','Ricezione / Difesa','Muro']})
        stats[key][sk][e['fundamental']][e['outcome']]+=1
    return render_template('report.html', state=state, stats=stats, team=load_team())

@app.post('/api/save')
def save():
    os.makedirs(DATA_DIR,exist_ok=True)
    name=datetime.now().strftime('partita_%Y%m%d_%H%M%S.json')
    with open(os.path.join(DATA_DIR,name),'w',encoding='utf-8') as f: json.dump(state,f,ensure_ascii=False,indent=2)
    return jsonify({'file':name})

if __name__=='__main__': app.run(host='0.0.0.0',port=5000,debug=True)
