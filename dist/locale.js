'use strict';
let masri = false;
try { masri = localStorage.getItem('open-voice-language') === 'ar-EG'; } catch {}
const egyptian = new Map(Object.entries({
  'Today':'النهارده','Journey':'الرحلة','Practice':'التمرين','The pals':'الشخصيات','Review':'المراجعة','Progress':'تقدّمك',
  'Skip to content':'روح للمحتوى','Open Voice · English for real conversations':'Open Voice · إنجليزي للمواقف الحقيقية',
  'Your journey':'رحلتك','Your English journey':'رحلتك في الإنجليزي','Choose where to go':'اختار هتروح فين',
  'ENGLISH PRACTICE':'تمرين إنجليزي','Find your voice':'اتكلم بطريقتك','in English.':'بالإنجليزي.',
  'Speak, listen, and write your way through everyday conversations and real-life situations.':'اتمرّن على الكلام والسماع والكتابة في محادثات ومواقف بتحصل كل يوم.',
  'Start practicing':'ابدأ التمرين','Continue practicing':'كمّل التمرين','Explore the map':'شوف الخريطة','Up next':'التمرين الجاي',
  'Open lesson':'افتح الدرس','Practice again':'اتمرّن تاني','Explore unit':'شوف الوحدة','Completed':'خلّصت','✓ Completed':'✓ خلّصت',
  'Build your foundation':'ابدأ من الأساسيات','Grow your fluency':'اتكلم بطلاقة أكتر','Use English in context':'استخدم الإنجليزي في مواقف حقيقية',
  'Everyday English':'إنجليزي كل يوم','Express Yourself':'عبّر عن نفسك','English at Work':'الإنجليزي في الشغل',
  'Travel & City Life':'السفر والحياة في المدينة','Social English':'الإنجليزي مع الصحاب','Study & Ideas':'الدراسة والأفكار','Independent English':'إنجليزي لمواقف أصعب',
  'Start conversations, make requests, and talk about your day.':'ابدأ محادثة، اطلب اللي محتاجه، واتكلم عن يومك.',
  'Tell clearer stories, describe feelings, and explain your opinions.':'احكي حكايات أوضح، وصف إحساسك، واشرح رأيك.',
  'Write for a professional audience, handle interviews, and speak in meetings.':'اكتب للشغل، رد في الإنترفيو، واتكلم في الاجتماعات.',
  'Find your way, book a room, and handle changes on the move.':'اسأل عن الطريق، احجز أوضة، واتعامل مع تغييرات السفر.',
  'Make plans, share stories, and keep friendships going in English.':'رتّب خروجة، احكي حكاية، وخليك على تواصل بالإنجليزي.',
  'Follow a discussion, explain a source, and defend an idea.':'تابع النقاش، اشرح المصدر، ودافع عن فكرتك.',
  'Adjust your tone, handle questions, and put your skills together.':'غيّر أسلوبك حسب الموقف، رد على الأسئلة، واجمع مهاراتك.',
  'First conversations':'أول محادثات','Around town':'مشاوير في المدينة','Talk about your day':'اتكلم عن يومك',
  'Stories and routines':'الحكايات والعادات','Feelings and boundaries':'المشاعر والحدود','Opinions and evidence':'الرأي والدليل',
  'Career stories':'حكايات من الشغل','Workplace conversations':'محادثات الشغل','Present and persuade':'اعرض فكرتك وأقنع اللي قدامك',
  'Getting around':'المواصلات والاتجاهات','Hotels and bookings':'الفنادق والحجز','Travel checkpoint':'تحدّي السفر',
  'Invitations and plans':'العزومات والخطط','Stories and reactions':'الحكايات وردود الفعل','Social checkpoint':'تحدّي المحادثة',
  'Study conversations':'محادثات الدراسة','Reading and argument':'القراية والحُجّة','Discussion checkpoint':'تحدّي النقاش',
  'Tone and nuance':'النبرة والمعنى','Live questions':'أسئلة على الهوا','Capstone checkpoint':'التحدّي النهائي',
  'Speaking':'كلام','Listening':'سماع','Reading':'قراية','Writing':'كتابة','Grammar':'قواعد','Vocabulary':'كلمات وتعبيرات','Pronunciation':'نُطق','Role-play':'تمثيل موقف','All':'الكل',
  'Pick a world or jump straight into a unit. Every practice you finish lights up the map.':'اختار عالم أو ادخل على وحدة على طول. كل درس بتخلّصه بيبان على الخريطة.',
  'Practice studio':'استوديو التمرين','Choose the English skill you want to work on today.':'اختار مهارة الإنجليزي اللي عايز تتمرّن عليها النهارده.',
  'Longer practice':'تمارين أطول','Listening Lab':'معمل السماع','Conversation simulator':'محاكي المحادثة',
  'Summarize a voice note and respond when plans change.':'لخّص رسالة صوتية وردّ لما الخطة تتغيّر.',
  'Give an opinion, answer an interview question, or speak up about a deadline.':'قول رأيك، جاوب على سؤال إنترفيو، أو اتكلم عن معاد التسليم.',
  'Open Listening Lab':'افتح معمل السماع','Open simulator':'افتح المحاكي',
  'Meet the pals':'اتعرّف على الشخصيات','Pick a plush guide and try one of their lessons.':'اختار شخصية وجرّب درس معاها.',
  'Grammar detective':'محلّلة القواعد','Conversation partner':'صاحب المحادثة','Listening enthusiast':'بيحب السماع','Word collector':'بتجمع التعبيرات',
  'Learning buddy':'صاحب التعلّم','Role-play host':'مقدّمة المواقف','Reflective writer':'صاحبة الكتابة','Discussion host':'مقدّم النقاش','Pronunciation buddy':'صاحب النُطق',
  'Your progress':'تقدّمك','Your completed lessons and practice notes are saved in this browser.':'دروسك اللي خلّصتها وإجاباتك المكتوبة بتتحفظ على المتصفح ده.',
  'Browser storage is unavailable. Your progress is available during this visit.':'الحفظ على المتصفح مش متاح. تقدّمك هيفضل موجود طول الزيارة دي.',
  'Practice history':'سجل التمارين','View earlier conversation practice':'شوف تمارين المحادثة القديمة',
  'Your completed lessons will appear here.':'الدروس اللي تخلّصها هتظهر هنا.','Completed with spoken practice.':'خلصت الدرس بتمرين صوتي.',
  'Close lesson':'اقفل الدرس','Play audio':'شغّل الصوت','Play slowly':'شغّل بالراحة','Show transcript':'اعرض الكلام المكتوب',
  'Audio is unavailable. You can open the transcript.':'الصوت مش متاح. ممكن تفتح الكلام المكتوب.',
  '✓ That’s it. Now use the pattern in your own response.':'✓ تمام! جرّب تستخدم التعبير في إجابة من عندك.',
  'Try again. Listen or read the model once more for a clue.':'جرّب تاني. اسمع أو اقرا المثال مرة كمان وخد منه تلميح.',
  'Your turn':'دورك','Record yourself':'سجّل صوتك','Record again':'سجّل تاني','Stop recording':'وقّف التسجيل','Recording':'التسجيل شغّال',
  'Practice notes (optional with a recording)':'إجابتك بالإنجليزي (اختيارية لو سجّلت صوتك)','Your response':'إجابتك بالإنجليزي',
  'Finish lesson':'خلّص الدرس','Add a response before finishing.':'ضيف إجابة قبل ما تخلّص.',
  'Lesson complete':'الدرس خلص','Done':'تمام','You finished the lesson and updated your journey map.':'خلّصت الدرس وتقدّمك ظهر على خريطة الرحلة.',
  'Review complete':'المراجعة خلصت','Your next review is scheduled.':'ميعاد المراجعة الجاية اتحدّد.',
  'Review room':'غرفة المراجعة','Revisit lessons when they’re due, or practice any completed lesson now.':'ارجع للدروس لما ييجي دور مراجعتها، أو راجع أي درس خلّصته دلوقتي.',
  'Due now':'جاهز للمراجعة','Coming up':'المراجعات الجاية','Nothing is due right now.':'مفيش مراجعات مطلوبة دلوقتي.',
  'Finish a lesson to start your review queue.':'خلّص درس عشان تبدأ المراجعة.','Review lesson':'راجع الدرس',
  'Daily goal':'هدف النهارده','Current streak':'أيام متتالية','Review due':'دروس للمراجعة','Change daily goal':'غيّر الهدف اليومي',
  'Aim for one to three lessons a day. Reviews count too.':'حاول تخلّص من درس لتلاتة في اليوم. المراجعة بتتحسب كمان.',
  'Recording is unavailable here. You can write your practice response.':'التسجيل مش متاح هنا. ممكن تكتب إجابتك.',
  'Listen back before finishing. This recording stays in the lesson.':'اسمع تسجيلك قبل ما تخلّص. التسجيل بيفضل جوّه الدرس.',
  'No audio was captured. Try again or write your response.':'الصوت متسجّلش. جرّب تاني أو اكتب إجابتك.',
  'The microphone is unavailable. You can write your response.':'الميكروفون مش متاح. ممكن تكتب إجابتك.',
  'Look for the clue. What changed?':'بص على التلميح. إيه اللي اتغيّر؟',
  'Take your time. We can start with one sentence.':'خد وقتك. ممكن نبدأ بجملة واحدة.',
  'Listen once for the main idea, then replay for the details.':'اسمع مرة عشان تعرف الفكرة، وبعدين اسمع تاني عشان التفاصيل.',
  'Where else could you use that phrase?':'ممكن تستخدم التعبير ده في موقف تاني إزاي؟',
  'I’ll go first. Then we can try it together.':'هبدأ أنا. وبعد كده نجرّب سوا.',
  'I’ll set the scene. You take it from there!':'هقولك الموقف، وإنت كمّل!',
  'Which detail would make the sentence clearer?':'إيه التفصيلة اللي هتخلّي الجملة أوضح؟',
  'What example would help someone see your point?':'إيه المثال اللي يخلّي اللي قدامك يفهم رأيك؟',
  'Try it slowly first. Then say the whole phrase.':'جرّب بالراحة الأول، وبعدين قول التعبير كله.'
}));
function tr(value) {
  if (!masri) return value;
  if (egyptian.has(value)) return egyptian.get(value);
  const total = value.match(/^(\d+) of (\d+) lessons complete$/);
  if (total) return `خلّصت ${total[1]} من ${total[2]} درس`;
  const unit = value.match(/^(\d+) \/ (\d+) complete$/);
  if (unit) return `خلّصت ${unit[1]} من ${unit[2]}`;
  if (value.startsWith('Practice with ')) return 'اتمرّن مع ' + value.slice(14);
  if (value === 'lessons complete') return 'دروس خلّصتها';
  if (value === 'skills practiced') return 'مهارات اتمرّنت عليها';
  return value;
}
function localize(root) {
  if (!masri) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.parentElement.closest('[data-english], #history details p')) continue;
    const original = node.nodeValue.trim();
    if (!original) continue;
    const translated = original.split(' · ').map(tr).join(' · ');
    node.nodeValue = node.nodeValue.replace(original, translated);
  }
  for (const node of root.querySelectorAll('[aria-label]')) node.setAttribute('aria-label', tr(node.getAttribute('aria-label')));
}
const lessonNames = [
  'عرّف نفسك','خلّي الكلام يكمّل','اطلب في كافيه','اسمع معاد المقابلة','لاحظ زمن الماضي','شدّد على الكلمة المهمة',
  'رتّب الأحداث','اتكلم عن اللي بيشجّعك','بيّن إنك فاهم شعور اللي قدامك','حط حدود بأدب','قول رأيك وادّي مثال','فرّق بين الحقيقة والرأي',
  'اكتب نقطة أقوى في السي ڤي','اشرح دورك في المشروع','عرّف نفسك للشغل','نبّه إن التسليم ممكن يتأخّر','أكّد تعليمات تسليم الوردية','اتّفق على معاد للتسليم','رتّب كلامك في العرض','قارن بين اختيارين',
  'اسأل عن الطريق','افهم تغيير الرصيف','اعمل تسجيل دخول في الفندق','اشرح مشكلة في الأوضة','بلّغ عن حاجة ضاعت','جهّز خطة بديلة للسفر',
  'اعزم حد على خروجة','اقترح وقت تاني','ردّ على خبر','استخدم الماضي المستمر','اكتب رسالة اعتذار','اتطمن على صاحبك',
  'اطلب توضيح','التقط الفكرة الأساسية','حدّد حدود الادّعاء','عبّر عن كلام المصدر بطريقتك','اعترف بوجهة نظر تانية','لخّص في دقيقة',
  'خفّف درجة التأكيد','غيّر أسلوب الطلب حسب اللي بتكلمه','اتأكد من قصد السؤال','ردّ على سؤال صعب','اعرض اقتراح','ابعث متابعة بعد الملاحظات'
];
worlds.flatMap(world => world.units.flatMap(([,items]) => items)).forEach((item, i) => egyptian.set(item[1], lessonNames[i] ?? item[1]));
const promptHelp = [
  'عرّف نفسك في تلات جمل. قول إنت منين وإيه هوايتك.', 'ردّ على كلامه بجملة قصيرة واسأله سؤال يكمّل المحادثة.',
  'اطلب مشروب، وبعدها اطلب حجم تاني لو الحجم اللي عايزه خلص.', 'ابعت لصاحبك رسالة فيها المعاد والمكان والخطة البديلة.',
  'اكتب جملة عن عادة وجملة عن حاجة عملتها امبارح.', 'قول تصحيح اليوم مرتين واسمع لو اليوم الجديد واضح.',
  'احكي عن خطة اتغيّرت باستخدام first وthen وfinally.', 'قول إيه اللي بيشجّعك تكمّل. استخدم because وادّي مثال.',
  'بيّن إنك فاهم إحساس الشخص واسأله سؤال يوضّح اللي حصل.', 'اعتذر عن مكالمة متأخرة واقترح معاد تاني.',
  'اختار بين نقاش ومشروع جماعي وادّي سبب ومثال.', 'اكتب ملاحظة ممكن تتأكد منها ورأي عن نفس الموضوع.',
  'ابدأ بفعل واضح واكتب عملت إيه وإيه النتيجة اللي تقدر تثبتها.', 'احكي عن دورك في مشروع وقرار أخدته ونتيجته.',
  'اكتب تعريف من جملتين يربط اهتمامك بمثال حقيقي.', 'اشرح خطر ممكن يأخّر الشغل وتأثيره واقترح خطوة عملية.',
  'قول التعليمات بطريقتك واسأل سؤال للتوضيح.', 'اقترح اختيارين واقعيين واسأل أنهي واحد أهم.',
  'سجّل مقدمة قصيرة لعرض وقول هتتكلم عن إيه في كل جزء.', 'قارن باستخدام whereas وقول إيه المهم وأنهي اختيار ترشّحه.',
  'اسأل عن الطريق لمكان وكرّر الاتجاهات عشان تتأكد.', 'ابعت رسالة لصاحبك برقم الرصيف الجديد والتأخير.',
  'قول إن عندك حجز واسأل الفطار بيبدأ إمتى.', 'اشرح المشكلة واطلب حل ينفع يتنفّذ.',
  'اكتب رسالة فيها الحاجة اللي ضاعت وشكلها وآخر مكان شوفتها فيه.', 'قول لصاحبك هتعملوا إيه لو المواصلات اتأخّرت.',
  'اعزم صاحبك على مكان واقترح معاد.', 'اعتذر بذوق عن المعاد واقترح معاد محدد تاني.',
  'ردّ على الخبر واسأل سؤال طبيعي يكمّل الكلام.', 'احكي موقف قصير باستخدام “I was … when …”.',
  'اعتذر عن حاجة فوّتها واشرح باختصار واقترح خطوة بعدها.', 'قول إيه الجديد عندك واسأل صاحبك أخباره.',
  'اسأل المدرّس عن جزء مش واضح في المطلوب.', 'لخّص التعليمات لزميلك في جملة.',
  'اكتب استنتاج بحذر عن نتيجة استبيان صغير.', 'قول نتيجة الاستبيان بطريقتك من غير ما تزود درجة التأكيد.',
  'بيّن إنك فاهم رأي زميلك وقدّم رأي مختلف مع سبب.', 'لخّص النقاش في تلات جمل واختم بسؤال مفتوح.',
  'خلّي الجملة اقتراح بحذر وضيف شرط.', 'اكتب نفس الطلب مرة لصاحبك ومرة لزميل جديد.',
  'قول السؤال الصعب بطريقتك واتأكد إنك فهمته صح.', 'قول اللي تعرفه واقترح طريقة تتأكد بيها من الباقي.',
  'سجّل اقتراح في دقيقة فيه المشكلة والتوصية والخطوة الجاية.', 'لخّص القرار ومين هيعمل الخطوة الجاية وإمتى هتتابع.'
];
const arabicHelp = Object.fromEntries(worlds.flatMap(world => world.units.flatMap(([,items])=>items)).map((item,i)=>[item[0],promptHelp[i]]));
egyptian.set('English examples and answers stay in English.','الأمثلة والإجابات بتفضل بالإنجليزي.');
egyptian.set('Main navigation','القائمة الرئيسية');
