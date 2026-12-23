await ready
check(last.rows[0][1]===100 && last.rows[1][1]===50,'ranking')
$('ram').value='2';await fit();check($('best').textContent==='Нет вариантов','memory')
await detect()
$('mode').selectedIndex=1;change();check(!$('local').hidden,'local')
$('mode').selectedIndex=0;change()
check($('export').disabled,'no stale rank')
$('tasks').value='[{}]';await compare()
check($('export').disabled && $('toast').textContent.includes('prompt'),'invalid task')
$('tasks').value=JSON.stringify(await host('tasks'),null,2);await compare()
check(last.attempts.length===4 && $('audit').textContent.includes('Paris'),'audit')
return 'PASS · ranking, RAM, mode'
