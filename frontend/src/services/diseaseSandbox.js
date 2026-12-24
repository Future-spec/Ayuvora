const liveDataNote = 'This prototype has no live surveillance connection, so it cannot report current case counts or whether cases are rising in your area. Check your local public-health department for current case counts and advisories.'

const diseaseGuides = [
  {
    names: ['dengue'],
    name: 'Dengue',
    kind: 'virus',
    spread: 'Dengue is mainly spread through the bite of an infected Aedes mosquito; it is not usually spread directly from person to person.',
    precautions: [
      'Remove standing water and clean or cover water containers at least weekly so mosquitoes cannot breed.',
      'Use insect repellent as directed, wear long sleeves and trousers, and use screens or mosquito nets.',
      'A person with dengue should also avoid mosquito bites while ill, so mosquitoes do not pick up and spread the virus.'
    ],
    care: 'There is no specific antiviral cure. A clinician can assess the illness and recommend supportive care, which may include rest and fluids. Ask a healthcare professional what is safe for fever or pain; aspirin and ibuprofen are generally avoided with suspected dengue because of bleeding risk. Do not start or stop medicines based on this demo.',
    urgent: 'Seek urgent care for severe abdominal pain, repeated vomiting, bleeding from the nose or gums, blood in vomit or stool, difficulty breathing, unusual drowsiness or restlessness, or cold/clammy skin. Warning signs can appear as the fever goes away.',
    symptoms: 'Dengue can cause fever, headache, pain behind the eyes, muscle or joint pain, nausea, rash, or tiredness. Symptoms overlap with other illnesses, so this tool cannot diagnose dengue.',
    sources: [
      ['WHO: Dengue and severe dengue', 'https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue'],
      ['CDC: Clinical care of dengue', 'https://www.cdc.gov/dengue/hcp/clinical-care/index.html']
    ]
  },
  {
    names: ['malaria'],
    name: 'Malaria',
    kind: 'parasitic infection',
    spread: 'Malaria is caused by Plasmodium parasites, usually spread through the bite of an infected Anopheles mosquito. It does not usually spread through casual contact.',
    precautions: [
      'Use insecticide-treated bed nets, repellent, window screens, and clothing that covers skin, especially from dusk to dawn.',
      'If travelling to an area where malaria occurs, ask a travel-health professional whether preventive medicine is recommended.',
      'Reduce mosquito breeding around homes where local public-health guidance recommends it.'
    ],
    care: 'Malaria needs prompt testing and prescription antimalarial treatment. The right medicine depends on the parasite, illness severity, location, and drug resistance; a clinician must choose it. Severe malaria is a medical emergency. Do not use leftover medication or treat it based on this demo.',
    urgent: 'Fever after visiting a malaria-risk area needs urgent same-day medical assessment. Seek emergency care for confusion, seizures, difficulty breathing, fainting, or rapidly worsening illness.',
    symptoms: 'Malaria may cause fever, chills, headache, muscle aches, or fatigue. Symptoms can appear after travel and can become severe, so prompt professional assessment matters.',
    sources: [
      ['WHO: Malaria', 'https://www.who.int/news-room/fact-sheets/detail/malaria'],
      ['CDC: Malaria diagnosis and treatment', 'https://www.cdc.gov/malaria/hcp/clinical-guidance/index.html']
    ]
  },
  {
    names: ['influenza', 'flu'],
    name: 'Seasonal influenza (flu)',
    kind: 'virus',
    spread: 'Influenza viruses mainly spread through respiratory particles from an infected person, particularly during close contact.',
    precautions: [
      'Stay up to date with seasonal flu vaccination.',
      'Improve indoor ventilation, cover coughs and sneezes, wash hands, and stay home while ill when possible.',
      'Follow local health guidance about masks or extra precautions during outbreaks, especially around people at higher risk.'
    ],
    care: 'Most people need rest and fluids. Prescription antiviral medicines can help some people, especially when started early or when someone is at higher risk; contact a healthcare professional promptly to ask. Antibiotics do not treat influenza viruses.',
    urgent: 'Get urgent medical care for difficulty breathing, persistent chest or abdominal pain, confusion, seizures, severe weakness, dehydration, or symptoms that improve and then become worse.',
    symptoms: 'Flu often comes on suddenly and may cause fever or chills, cough, sore throat, body aches, headache, and fatigue. Not everyone with flu has a fever.',
    sources: [
      ['WHO: Influenza (seasonal)', 'https://www.who.int/news-room/fact-sheets/detail/influenza-(seasonal)'],
      ['CDC: Treating flu with antiviral drugs', 'https://www.cdc.gov/flu/treatment/index.html']
    ]
  },
  {
    names: ['covid', 'covid-19', 'coronavirus'],
    name: 'COVID-19',
    kind: 'virus',
    spread: 'COVID-19 is caused by the SARS-CoV-2 virus and spreads through infectious respiratory particles, particularly in close contact and crowded or poorly ventilated indoor spaces.',
    precautions: [
      'Follow local recommendations for COVID-19 vaccination and testing.',
      'Improve indoor ventilation; consider a well-fitting mask in crowded indoor settings or around people at higher risk.',
      'Stay home and limit contact with others when sick, following current local guidance.'
    ],
    care: 'Care depends on symptoms and personal risk. People at higher risk should contact a healthcare professional quickly because prescription antiviral treatment, when appropriate, must be started within a limited time and can interact with other medicines. Do not self-prescribe.',
    urgent: 'Seek emergency care for difficulty breathing, persistent chest pain or pressure, new confusion, inability to wake or stay awake, or pale, grey, or blue-looking lips or skin.',
    symptoms: 'COVID-19 can cause fever, cough, sore throat, congestion, fatigue, body aches, headache, or changes in taste or smell. Symptoms vary and can overlap with other infections.',
    sources: [
      ['WHO: Coronavirus disease (COVID-19)', 'https://www.who.int/news-room/fact-sheets/detail/coronavirus-disease-(covid-19)'],
      ['CDC: COVID-19 clinical care', 'https://www.cdc.gov/covid/hcp/clinical-care/index.html']
    ]
  },
  {
    names: ['cholera'],
    name: 'Cholera',
    kind: 'bacterial infection',
    spread: 'Cholera is caused by bacteria and is usually acquired by drinking water or eating food contaminated with the bacteria. It can spread where clean water and sanitation are limited.',
    precautions: [
      'Use safe treated or boiled water for drinking and food preparation, and wash hands with soap.',
      'Follow local public-health advice about sanitation, food safety, and oral cholera vaccination during outbreaks.',
      'Avoid untreated water and food prepared with unsafe water.'
    ],
    care: 'Prompt rehydration is essential. Oral rehydration solution can be lifesaving; severe dehydration requires urgent medical care and may need intravenous fluids. A clinician decides whether antibiotics are appropriate. Do not delay care or rely on this demo.',
    urgent: 'Seek urgent care for sudden watery diarrhea, repeated vomiting, intense thirst, very little urine, dizziness, unusual sleepiness, or other signs of dehydration. Cholera can become severe quickly.',
    symptoms: 'Many infections are mild, but cholera can cause sudden watery diarrhea and dehydration. Symptoms like these during a local outbreak need prompt professional attention.',
    sources: [
      ['WHO: Cholera', 'https://www.who.int/news-room/fact-sheets/detail/cholera'],
      ['CDC: Treating cholera', 'https://www.cdc.gov/cholera/treatment/index.html']
    ]
  }
]

function guideForQuestion(question) {
  const normalized = question.toLowerCase()
  return diseaseGuides.find((guide) => guide.names.some((name) =>
    new RegExp(`\\b${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'i').test(normalized)
  ))
}

export function getDiseaseReply(question) {
  const guide = guideForQuestion(question)
  if (!guide) {
    return {
      title: 'Choose a supported disease for this prototype',
      sections: [{
        title: 'Available topics',
        text: `This static demo currently covers ${diseaseGuides.map(({ name }) => name).join(', ')}. Mention one in your question. It does not connect to an AI agent or live public-health data.`
      }],
      sources: []
    }
  }

  return {
    title: `${guide.name} (${guide.kind}) overview (prototype guidance)`,
    sections: [
      { title: 'How it spreads', text: `${guide.spread} ${liveDataNote}` },
      { title: 'Precautions', points: guide.precautions },
      { title: 'Treatment and care', text: guide.care },
      { title: 'Get urgent medical care', text: `${guide.urgent} Do not wait for a chatbot response if someone is seriously unwell.` },
      { title: 'Symptoms and next steps', text: `${guide.symptoms} Contact a healthcare professional for evaluation, especially if symptoms are worsening or the person is at higher risk. This tool cannot diagnose illness.` }
    ],
    sources: guide.sources.map(([label, href]) => ({ label, href }))
  }
}
