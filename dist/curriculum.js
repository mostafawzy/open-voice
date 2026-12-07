'use strict';
const pals = {
  pip: ['Pip','Grammar detective','Look for the clue. What changed?'],
  teddy: ['Teddy','Conversation partner','Take your time. We can start with one sentence.'],
  echo: ['Echo','Listening enthusiast','Listen once for the main idea, then replay for the details.'],
  cleo: ['Cleo','Word collector','Where else could you use that phrase?'],
  sprout: ['Sprout','Learning buddy','I’ll go first. Then we can try it together.'],
  sunny: ['Sunny','Role-play host','I’ll set the scene. You take it from there!'],
  lulu: ['Lulu','Reflective writer','Which detail would make the sentence clearer?'],
  finn: ['Finn','Discussion host','What example would help someone see your point?'],
  milo: ['Milo','Pronunciation buddy','Try it slowly first. Then say the whole phrase.']
};

// Each lesson has a model, a comprehension check, and a transfer task.
const worlds = [
  {id:'everyday', name:'Everyday English', level:'A1–A2', color:'mint', icon:'☀', summary:'Start conversations, make requests, and talk about your day.', units:[
    ['First conversations',[
      ['intro','Introduce yourself','Speaking','sprout','Hi, I’m Sam. I’m from Cairo. In my free time, I like drawing.','Which phrase introduces a hobby?',['I’m from Cairo.','In my free time, I like drawing.','Hi, I’m Sam.'],1,'Introduce yourself in three sentences. Include where you’re from and one hobby.'],
      ['follow','Keep a chat going','Speaking','teddy','A: I usually cook after work. B: That sounds fun. What do you like to make?','Which reply asks for more detail?',['I cook too.','That’s all.','What do you like to make?'],2,'Reply to “I play football on Fridays” with a short reaction and a follow-up question.']]],
    ['Around town',[
      ['cafe','Order at a café','Role-play','sunny','Hi! What can I get you? We’re out of oat milk today.','Which response politely changes the order?',['Could I have regular milk instead?','Give it now.','I was milk.'],0,'Order a drink, then ask for a different size when the one you want is unavailable.'],
      ['meet','Catch the meeting time','Listening','echo','Let’s meet outside the station at quarter past six. If it rains, wait inside by the ticket machine.','When will they meet?',['6:45','6:15','5:45'],1,'Tell a friend the time, place, and backup plan in one short message.']]],
    ['Talk about your day',[
      ['past','Spot the past tense','Grammar','pip','I go to the gym on Mondays. Yesterday, I went after work.','Which verb fits: Yesterday, I ___ home early?',['go','going','went'],2,'Write one sentence about a habit and one about what you did yesterday.'],
      ['stress','Stress the important word','Pronunciation','milo','Can we meet on Friday? I mean Saturday, not Friday.','Which word should stand out when you correct the day?',['Saturday','we','on'],0,'Say the correction twice. Listen back and check whether the new day stands out.']]]
  ]},
  {id:'express',name:'Express Yourself',level:'A2–B1',color:'peach',icon:'✦',summary:'Tell clearer stories, describe feelings, and explain your opinions.',units:[
    ['Stories and routines',[
      ['sequence','Put events in order','Writing','lulu','First, I checked the schedule. Then, I called the office. Finally, I booked a new time.','Which word introduces the last event?',['Then','Finally','First'],1,'Describe a recent change of plans using first, then, and finally.'],
      ['motivation','Talk about what motivates you','Vocabulary','cleo','I keep practicing because I enjoy seeing my progress. My friend practices to earn a certificate.','Which phrase describes a personal reason?',['To earn a certificate','To get a reward','Because I enjoy seeing my progress'],2,'Explain one thing that helps you keep going. Use because and give an example.']]],
    ['Feelings and boundaries',[
      ['empathy','Acknowledge how someone feels','Listening','echo','I’m frustrated. I thought the deadline was next week, and now I’m worried I’ll miss it.','Which response shows you understood?',['So the earlier deadline caught you by surprise?','You never care.','The deadline is irrelevant.'],0,'Respond in one sentence that acknowledges the feeling and one question that checks what happened.'],
      ['balance','Set a polite boundary','Role-play','teddy','Could you join a call at eight tonight? I’d like to finish this today.','Which response sets a boundary and offers an alternative?',['Whatever.','I can’t tonight, but I can talk tomorrow morning.','I am doing a boundary.'],1,'Decline a late call, offer another time, and ask if it works.']]],
    ['Opinions and evidence',[
      ['opinion','Give an opinion with an example','Speaking','finn','I’d choose the workshop because we could practice. For example, we could work in pairs.','Which phrase introduces supporting evidence?',['I’d choose','We could','For example'],2,'Choose between a class discussion and a group project. Give one reason and one example.'],
      ['evidence','Separate fact from opinion','Reading','finn','The survey had 60 responses. I think the new schedule is better for everyone.','Which statement can you verify by counting?',['The survey had 60 responses.','The new schedule is better.','Everyone prefers it.'],0,'Write one verifiable observation about a class or project and one opinion about it.']]]
  ]},
  {id:'work',name:'English at Work',level:'B1–B2',color:'violet',icon:'✹',summary:'Write for a professional audience, handle interviews, and speak in meetings.',units:[
    ['Career stories',[
      ['cv','Write a stronger CV bullet','Writing','lulu','Built a registration form and reduced manual data entry for a team of five.','Which word starts the bullet with a concrete action?',['Manual','Built','Five'],1,'Write a CV bullet with an action verb, what you did, and an outcome you can support.'],
      ['interview','Describe your own contribution','Speaking','teddy','I built the registration form because our team needed to track attendance. We tested it with three classmates before launch.','What clarifies the speaker’s role?',['Our team needed to track attendance.','Before launch.','I built the registration form.'],2,'Describe your role in a project. Explain one decision you made and its result.'],
      ['profile','Write a professional introduction','Writing','cleo','I’m a junior developer interested in accessible tools. I recently built a site that helps students find workshops.','Which detail supports the claim about the speaker’s interests?',['A site that helps students find workshops','I’m a junior developer','I’m interested'],0,'Write a two-sentence profile that connects a real interest with a concrete example.']]],
    ['Workplace conversations',[
      ['team','Flag a deadline risk','Role-play','sunny','We’re on track to show the tested features. The export still has a bug, so I recommend we demo it separately next week.','Which phrase introduces the proposed action?',['Still has a bug','I recommend we','We’re on track'],1,'Tell a manager about a risk, explain its impact, and suggest a realistic next step.'],
      ['readiness','Confirm a shift handover','Listening','echo','Please check the equipment before your shift, then tell the supervisor if anything is missing.','What should you do after checking the equipment?',['Start a new shift','Skip the supervisor','Report anything missing'],2,'Repeat the two instructions back in your own words and ask one clarifying question.'],
      ['priorities','Negotiate a deadline','Speaking','teddy','I can finish the report today or revise the slides by noon. Which is more urgent?','Which phrase invites the team to choose a priority?',['Which is more urgent?','I can finish','By noon'],0,'Offer two realistic options when you have overlapping deadlines and ask which comes first.']]],
    ['Present and persuade',[
      ['present','Signpost a presentation','Pronunciation','milo','First, I’ll explain the problem. Next, I’ll show our approach. Finally, I’ll take questions.','Which word signals the move to the second part?',['Finally','Next','First'],1,'Record a short introduction to a presentation with three clearly signposted parts.'],
      ['decision','Compare two options','Speaking','finn','The early slot costs less, whereas the later slot works for more people. I’d choose the later slot because attendance matters most.','Which word signals contrast?',['Most','Because','Whereas'],2,'Compare two options using whereas. Identify the criterion that matters most and make a recommendation.']]]
  ]}
];
