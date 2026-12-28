// Hand-written stories about finished deals, taken only from the linked reports (read 28 December 2026).
// q question, d standfirst, c chapters: [heading, text, {day, on: [club, stage], big: [figure, label], src: [name, link]}],
// h every report we logged: [date, source, headline, stage, link]. All of it is our own text, checked by hand.
const STORIES = {
"morgan-rogers": {
 n: "Morgan Rogers", f: "Aston Villa", t: "Chelsea", day: "2026-07-21",
 q: "Everyone said Arsenal. Rogers joined Chelsea.",
 d: "For a month last summer, the reports pointed one way. Then it was settled in four days.",
 c: [
 ["Arsenal made him their first choice","The Guardian said Arsenal were confident of a deal, though he could cost up to £100m. Villa didn’t want to sell. Chelsea got half a sentence.",{day:"2026-06-22",on:["Arsenal","interest"],src:["The Guardian","https://www.theguardian.com/football/2026/jun/22/arsenal-make-morgan-rogers-top-target-in-transfer-window"]}],
 ["He was said to be keen","That evening the BBC’s gossip column carried a report that Rogers liked the idea too.",{day:"2026-06-22",on:["Arsenal","interest"],src:["BBC Sport","https://www.bbc.co.uk/sport/football/articles/ckg84mz08d8o"]}],
 ["Three weeks later, still only interest","Sky Sports expected Arsenal to make an approach. Our number would still have been 15%, because we had logged no report of talks.",{day:"2026-07-17",on:["Arsenal","interest"],src:["Sky Sports","https://www.skysports.com/football/news/12691/13564260/morgan-rogers-transfer-news-arsenal-expected-to-make-approach-for-top-target-but-aston-villa-man-could-cost-more-than-100m"]}],
 ["A day later, Chelsea had agreed it","BBC Sport, Sky Sports and The Guardian all reported a £117m deal on 18 July. Arsenal weren’t willing to match the fee.",{day:"2026-07-18",on:["Chelsea","agreement"],big:["£117m","a record for a British player"],src:["BBC Sport","https://www.bbc.co.uk/sport/football/articles/c0ej1jyy8yyo"]}],
 ["On 21 July he signed","“For me, Chelsea are the biggest club in London,” he said. A month of interest from one club was worth less than one agreement with another.",{day:"2026-07-21",on:["Chelsea","official"],src:["Sky Sports","https://www.skysports.com/football/news/12691/13564944/morgan-rogers-transfer-news-chelsea-complete-record-breaking-117m-deal-to-sign-forward-from-aston-villa"]}]],
 h: [
  ["2026-06-18", "Dharmesh Sheth", "Rogers, midfield target and exits expected - Arsenal's summer transfer plans", "interest", "https://www.skysports.com/football/news/12691/13555268/arsenal-transfer-news-club-stepping-up-interest-in-morgan-rogers-with-several-players-facing-uncertain-futures-at-emirates"],
  ["2026-06-22", "The Guardian", "Arsenal make Villa’s Morgan Rogers their No 1 target in transfer window", "interest", "https://www.theguardian.com/football/2026/jun/22/arsenal-make-morgan-rogers-top-target-in-transfer-window"],
  ["2026-06-22", "BBC Sport", "Rogers keen on Arsenal move", "interest", "https://www.bbc.co.uk/sport/football/articles/ckg84mz08d8o"],
  ["2026-07-17", "Sky Sports", "Arsenal expected to make approach for No 1 target Rogers", "interest", "https://www.skysports.com/football/news/12691/13564260/morgan-rogers-transfer-news-arsenal-expected-to-make-approach-for-top-target-but-aston-villa-man-could-cost-more-than-100m"],
  ["2026-07-18", "BBC Sport", "Chelsea agree record £117m deal for Villa's Rogers", "agreement", "https://www.bbc.co.uk/sport/football/articles/c0ej1jyy8yyo"],
  ["2026-07-18", "Sky Sports", "Chelsea agree record £117m deal for Villa's Rogers", "agreement", "https://www.skysports.com/football/news/12691/13564758/morgan-rogers-transfer-news-chelsea-agree-record-117m-deal-for-aston-villa-forward-and-arsenals-no-1-target"],
  ["2026-07-18", "The Guardian", "Chelsea poised to sign Morgan Rogers from Aston Villa in record-breaking £117m deal", "medical", "https://www.theguardian.com/football/2026/jul/18/chelsea-morgan-rogers-aston-villa-117m"],
  ["2026-07-20", "Paul Merson", "'Rogers move is crazy money for a player Chelsea don't need!'", "here_we_go", "https://www.skysports.com/football/news/12691/13565204/morgan-rogers-to-chelsea-paul-merson-says-blues-do-not-need-to-spend-117m-on-aston-villa-forward-as-they-have-cole-palmer"],
  ["2026-07-21", "Sky Sports", "'Biggest club in London' - Chelsea sign Rogers in record-breaking £117m deal", "here_we_go", "https://www.skysports.com/football/news/12691/13564944/morgan-rogers-transfer-news-chelsea-complete-record-breaking-117m-deal-to-sign-forward-from-aston-villa"],
  ["2026-07-21", "The Guardian", "Morgan Rogers ‘excited to join biggest club in London’ after making £117m Chelsea move", "official", "https://www.theguardian.com/football/2026/jul/21/morgan-rogers-biggest-club-london-117m-chelsea-deal"],
 ],
},
"sandro-tonali": {
 n: "Sandro Tonali", f: "Newcastle United", t: "Tottenham Hotspur", day: "2026-07-06",
 q: "Newcastle said no to Spurs. Eleven days later they said yes.",
 d: "A rejected bid can look like the end of a story. This one was the middle.",
 c: [
 ["Spurs weren’t alone","Spurs joined a three-way fight in the middle of June. A day later Sky Sports said Manchester City were considering him too.",{day:"2026-06-16",on:["Tottenham Hotspur","interest"],src:["BBC Sport","https://www.bbc.com/sport/football/articles/cx2jykw8j42o"]}],
 ["Newcastle turned them down","On our scale that is a no, and a no is worth 2%. Read on its own, the deal looked finished.",{day:"2026-06-20",on:["Tottenham Hotspur","denied"],big:["£80m","offered by Spurs"],src:["Sky Sports","https://www.skysports.com/football/news/12040/13556200/sandro-tonali-transfer-news-tottenhams-80m-bid-rejected-by-newcastle-for-italy-midfielder"]}],
 ["One reporter said they’d be back","The next day Michael Bridge of Sky Sports explained why the rejection wasn’t the end for Spurs. He was right.",{day:"2026-06-21",on:["Tottenham Hotspur","interest"],src:["Sky Sports","https://www.skysports.com/watch/video/13556296/tottenham-hotspurs-80m-bid-for-newcastles-sandro-tonali-has-been-rejected"]}],
 ["Then the price went up","Spurs agreed a deal worth up to £100m on 1 July.",{day:"2026-07-01",on:["Tottenham Hotspur","agreement"],big:["£100m","at most, agreed"],src:["BBC Sport","https://www.bbc.co.uk/sport/football/articles/cx2xjlevpjpo"]}],
 ["He signed on 6 July","It took 20 days from the first report we logged. The Guardian put the fee at £92.5m, the BBC and Sky at up to £100m. When a club turns down a bid this winter, remember this one.",{day:"2026-07-06",on:["Tottenham Hotspur","official"],src:["The Guardian","https://www.theguardian.com/football/2026/jul/06/sandro-tonali-seals-move-to-tottenham-newcastle-transfer-window"]}]],
 h: [
  ["2026-06-16", "BBC Sport", "Spurs join three-way Tonali fight", "interest", "https://www.bbc.com/sport/football/articles/cx2jykw8j42o"],
  ["2026-06-17", "Sky Sports", "Man City consider move for Spurs target Tonali - alongside Anderson pursuit", "interest", "https://www.skysports.com/football/news/12040/13555099/sandro-tonali-transfer-news-man-city-consider-move-for-newcastle-midfielder-who-is-also-wanted-by-tottenham"],
  ["2026-06-20", "BBC Sport", "Newcastle reject Spurs bid of about £80m for Tonali", "denied", "https://www.bbc.com/sport/football/articles/cy4en7q3j77o"],
  ["2026-06-20", "Sky Sports", "Newcastle reject £80m Spurs bid for Tonali", "denied", "https://www.skysports.com/football/news/12040/13556200/sandro-tonali-transfer-news-tottenhams-80m-bid-rejected-by-newcastle-for-italy-midfielder"],
  ["2026-06-20", "Sky Sports", "Newcastle latest: Were Magpies right to turn down Tonali bid?", "rumour_link", "https://www.skysports.com/football/live-blog/12691/13025496/newcastle-transfer-news-rumours-and-gossip-live-updates-and-latest-on-deals-signings-loans-and-contracts"],
  ["2026-06-21", "Michael Bridge", "'They're not gonna go away' | Why rejected £80m bid for Tonali isn't end for Spurs", "interest", "https://www.skysports.com/watch/video/13556296/tottenham-hotspurs-80m-bid-for-newcastles-sandro-tonali-has-been-rejected"],
  ["2026-07-01", "BBC Sport", "Spurs agree deal worth up to £100m for Newcastle's Tonali", "agreement", "https://www.bbc.co.uk/sport/football/articles/cx2xjlevpjpo"],
  ["2026-07-01", "The Guardian", "Tottenham agree £100m deal to buy Sandro Tonali from Newcastle", "agreement", "https://www.theguardian.com/football/2026/jul/01/tottenham-sandro-tonali-agree-100m-deal-newcastle"],
  ["2026-07-02", "Sky Sports", "Tonali set for medical as Spurs agree record £100m deal with Newcastle", "medical", "https://www.skysports.com/football/news/12691/13559533/sandro-tonali-tottenham-agree-club-record-100m-deal-to-sign-newcastle-midfielder"],
  ["2026-07-06", "BBC Sport", "Tottenham seal £100m move for Newcastle's Tonali", "official", "https://www.bbc.co.uk/sport/football/articles/cx2jel145g5o"],
  ["2026-07-06", "Sky Sports", "Spurs smash transfer record again to sign Tonali in £100m deal", "official", "https://www.skysports.com/football/news/12691/13559730/sandro-tonali-tottenham-sign-italy-midfielder-in-club-record-100m-deal-from-newcastle"],
  ["2026-07-06", "Sky Sports", "Tonali out but Bruno to stay? Inside Newcastle's transfer plans", "agreement", "https://www.skysports.com/football/news/12691/13559175/inside-newcastles-transfer-plans-as-sandro-tonali-leaves-for-tottenham-and-magpies-eye-transformational-summer"],
  ["2026-07-06", "The Guardian", "Sandro Tonali seals £92.5m move to Tottenham on back of ‘magic’ sales pitch", "here_we_go", "https://www.theguardian.com/football/2026/jul/06/sandro-tonali-seals-move-to-tottenham-newcastle-transfer-window"],
 ],
},
};
