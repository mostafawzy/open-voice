'use strict';
// New locations extend the existing lesson IDs and saved progress.
worlds.push(
  {id:'travel',name:'Travel & City Life',level:'A1–A2',color:'peach',icon:'◇',summary:'Find your way, book a room, and handle changes on the move.',units:[
    ['Getting around',[
      ['directions','Ask for directions','Role-play','sunny','Excuse me, how do I get to the museum? It’s across from the library.','Where is the museum?',['Opposite the library','Inside the library','Behind the station'],0,'Ask how to reach a place, then repeat the directions back.'],
      ['train','Understand a platform change','Listening','echo','The train to Alexandria will now leave from platform four, ten minutes late.','Which platform should you go to?',['Two','Four','Ten'],1,'Text a friend with the new platform and the delay.']]],
    ['Hotels and bookings',[
      ['booking','Check in at a hotel','Role-play','teddy','Good evening. I have a reservation under Nour Hassan. Could I check in now?','What does “under Nour Hassan” tell the clerk?',['The room type','The arrival time','The name on the booking'],2,'Check in and ask what time breakfast starts.'],
      ['room','Describe a room problem','Speaking','sprout','The air conditioner isn’t working. Would it be possible to move to another room?','Which phrase asks politely for a solution?',['Would it be possible to…?','The air conditioner','Another room'],0,'Describe a problem and ask for one practical solution.']]],
    ['Travel checkpoint',[
      ['lost','Report a missing item','Writing','lulu','I left a small blue bag on the bus. It has a white tag and was under seat 12.','Which detail identifies where the bag was?',['Small','Under seat 12','White tag'],1,'Write a lost-and-found message that gives the item, appearance, and last known location.'],
      ['change','Make a backup travel plan','Speaking','finn','If the bus doesn’t arrive by six, we’ll take the metro instead.','What is the backup plan?',['Wait until seven','Walk home','Take the metro'],2,'Give a travel companion an if–then plan for a delay.']]]
  ]},
  {id:'social',name:'Social English',level:'A2–B1',color:'mint',icon:'✿',summary:'Make plans, share stories, and keep friendships going in English.',units:[
    ['Invitations and plans',[
      ['invite','Invite someone out','Speaking','teddy','Would you like to grab coffee on Saturday? We could meet around three.','Which phrase makes an invitation?',['Around three','Would you like to…?','We could meet'],1,'Invite a friend somewhere and suggest a time.'],
      ['reschedule','Suggest another time','Role-play','sunny','I’d love to, but I’m tied up on Saturday. How about Sunday instead?','What does “tied up” mean here?',['Lost','Free','Busy'],2,'Decline a time warmly and suggest a specific alternative.']]],
    ['Stories and reactions',[
      ['surprise','React to someone’s news','Listening','echo','I thought my interview went badly, but they offered me the job this morning!','How did the story end?',['They offered the speaker a job.','They cancelled the interview.','The speaker turned down the job.'],0,'Respond to the news, then ask a natural follow-up question.'],
      ['telling','Use past continuous','Grammar','pip','I was walking home when it started raining.','Which action was already in progress?',['It started raining.','I was walking home.','Both started together.'],1,'Tell a short story using “I was … when …”.']]],
    ['Social checkpoint',[
      ['apology','Write an apology message','Writing','lulu','Sorry I missed your call. I was on the metro. Can I call you back after dinner?','Which sentence offers the next step?',['I was on the metro.','Sorry I missed your call.','Can I call you back after dinner?'],2,'Apologize for a missed plan, explain briefly, and offer a next step.'],
      ['catchup','Catch up with a friend','Role-play','teddy','I haven’t seen you in ages. What have you been up to lately?','What is the speaker asking about?',['Recent activities','Tomorrow’s weather','A location'],0,'Answer with a recent update and ask how your friend has been.']]]
  ]},
  {id:'study',name:'Study & Ideas',level:'B1–B2',color:'violet',icon:'✧',summary:'Follow a discussion, explain a source, and defend an idea.',units:[
    ['Study conversations',[
      ['office','Ask for clarification','Role-play','sprout','When you say “compare the sources,” do you mean their conclusions or their methods?','What does the question clarify?',['The grade','The deadline','Which part of the sources to compare'],2,'Ask an instructor to clarify an ambiguous assignment instruction.'],
      ['notes','Catch the main point','Listening','echo','Keep the graphs for the appendix. For the main presentation, focus on what changed and why.','What belongs in the main presentation?',['What changed and why','Every graph','Only the appendix'],0,'Summarize the instruction for a teammate in one sentence.']]],
    ['Reading and argument',[
      ['claim','Identify a qualified claim','Reading','finn','The extra practice may help new learners, although we have only tested it with one group.','What limits the conclusion?',['There was no practice.','Only one group was tested.','Everyone improved.'],1,'Write a cautious interpretation of a small survey result.'],
      ['paraphrase','Paraphrase a source','Writing','lulu','The survey suggests that students prefer flexible deadlines when they have group assignments.','Which restatement preserves “suggests”?',['The survey proves flexible deadlines always work.','Students dislike group work.','The results point to a preference for flexibility in group tasks.'],2,'Restate the survey finding in your own words without making it more certain.']]],
    ['Discussion checkpoint',[
      ['counter','Acknowledge a counterpoint','Speaking','finn','I see why exams are useful, but projects can show how students apply what they’ve learned.','Which part acknowledges the other view?',['I see why exams are useful','Projects can show','What they’ve learned'],0,'Acknowledge a peer’s view before giving a different recommendation and a reason.'],
      ['summarize','Give a one-minute summary','Speaking','milo','The main takeaway is that flexible deadlines helped some teams. We still need more evidence.','What signals that the speaker is summarizing?',['More evidence','The main takeaway is','Some teams'],1,'Summarize a discussion in three sentences and end with an open question.']]]
  ]},
  {id:'independent',name:'Independent English',level:'B2+',color:'peach',icon:'✷',summary:'Adjust your tone, handle questions, and put your skills together.',units:[
    ['Tone and nuance',[
      ['hedge','Make a claim less absolute','Grammar','pip','This approach could help if we can get feedback early enough.','Which word makes the claim less definite?',['Enough','Early','Could'],2,'Rewrite “This solution will work” as a cautious recommendation with one condition.'],
      ['register','Adapt a request to the audience','Vocabulary','cleo','Hey, can you send it over? Could you share the report when you have a moment?','Which request has the more formal tone?',['Could you share the report when you have a moment?','Hey, can you send it over?','Both use exactly the same tone.'],0,'Write the same request first to a close friend and then to a new colleague.']]],
    ['Live questions',[
      ['clarify','Check the intent of a question','Listening','echo','Just to check, are you asking how we measured success or why we chose that metric?','What two things is the speaker distinguishing?',['Two deadlines','How they measured success and why they chose the metric','Two prices'],1,'Paraphrase a challenging question and ask the speaker if you understood it.'],
      ['reframe','Handle a difficult question','Role-play','sunny','That’s a fair question. We haven’t tested that case yet, but here’s what we know so far.','Which phrase sets a limit on the available evidence?',['That’s a fair question.','Here’s what we know.','We haven’t tested that case yet.'],2,'Answer a question you can only partly address. State what you know and suggest how to verify the rest.']]],
    ['Capstone checkpoint',[
      ['pitch','Present a proposal','Speaking','milo','I propose a pilot with one team. It would let us test the process before expanding it.','Why start with one team?',['To test before expanding','To cancel feedback','To expand immediately'],0,'Record a 60-second proposal with a problem, one recommendation, and a clear next step.'],
      ['recap','Write a follow-up after feedback','Writing','lulu','Thanks for the feedback. We agreed to test the new flow on Friday. I’ll send a summary of the results on Monday.','What commitment does the speaker make?',['To test on Monday','To send the results on Monday','To stop the trial'],1,'Summarize a decision, who owns the next action, and when you’ll follow up.']]]
  ]}
);
const stages = [
  ['foundations','Build your foundation','A1–A2',['everyday','travel']],
  ['fluency','Grow your fluency','A2–B1',['express','social']],
  ['applied','Use English in context','B1–B2+',['study','work','independent']]
];
