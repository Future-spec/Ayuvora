// Simulated sample values. Replace with backend data later.
export const COLORS = { watch: '#ffc857', medium: '#ff9f1c', high: '#e11d5c', navy: '#201c4a' }

export const ZONES = {
  Andheri: { pos: [19.1197, 72.8464], level: 'high', score: 0.91, days: '9 days',
    reasons: [['Fever visits +240%', 90], ['Pharmacy sales +180%', 72], ['Commuter link from Kurla', 50]] },
  Kurla: { pos: [19.0726, 72.8845], level: 'high', score: 0.84, days: '11 days',
    reasons: [['Fever visits +190%', 76], ['Pharmacy sales +140%', 60], ['Commuter link from Andheri', 55]] },
  Powai: { pos: [19.1176, 72.906], level: 'medium', score: 0.62, days: '14+ days',
    reasons: [['Fever visits +80%', 45], ['Pharmacy sales +60%', 35], ['Commuter link from Kurla', 40]] },
  Goregaon: { pos: [19.1663, 72.8526], level: 'medium', score: 0.55, days: '14+ days',
    reasons: [['Fever visits +65%', 38], ['Pharmacy sales +50%', 30], ['Commuter link from Andheri', 35]] },
}

export const SPREAD = [['Andheri', 'Powai'], ['Andheri', 'Kurla'], ['Kurla', 'Powai']]

export const STATS = [['12,480', 'Signals fused today'], ['4', 'Active alerts'],
  ['4.2 days', 'Earlier than labs'], ['Day 9', 'Bed shortage'], ['0.88 / 0.82', 'Precision / recall']]

export const SIGNALS = [['ER / clinic visits', '+240%'], ['Pharmacy sales', '+180%'],
  ['Commuter flow', '+90%'], ['Lab positivity', '+65%']]
