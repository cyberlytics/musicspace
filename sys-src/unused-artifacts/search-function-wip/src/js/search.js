const search = document.getElementById('search');
const searchContainer = document.querySelector('.search-container');
const searchInp = document.getElementById('searchinput');
const searchRes = document.getElementById('searchres');


//bildschirm aussen anklicken, dann schliessen der suche
search.addEventListener('click', function(event){
    search.style.display= 'none';
});

searchContainer.addEventListener('click', function(event){
    event.stopPropagation();
});

// User tippt irgendwo auf dem bilschirm, suche startet dann sofort
window.addEventListener('keydown', (event) => {
    // falls suche offen, dann überspringen
    if (search.style.display === 'flex') return;
    //systemtasten ignorien
    if (event.altKey || event.ctrlKey || event.metaKey || event.key.length != 1) return;

    search.style.display = 'flex';   // suchfeld einblenden
    searchInp.focus();

    searchInp.value = event.key;
    event.preventDefault();
})

if (searchInp){
    searchInp.addEventListener('input', async (event) =>{
        const targ = event.target.value.trim();
        if (targ.length != 0){
            const res = await searchSongs(targ);
            moveCamera(res, targ);
            
        }
        

    })
}

function moveCamera(data, query){
    searchRes.innerHTML = '';
    if (!data||data.x_coord == undefined){
        return;
    }
    const item = document.createElement('div');
    item.classList.add('search-item');
    item.innerHTML = `jump to ${query}`;
    item.addEventListener('click', () =>{
        console.log(`move camera to (${data.x_coord},${data.y_coord})`);

        if (window.mapViewport && typeof window.mapViewport.jumpTo === 'function') {
            window.mapViewport.jumpTo(data.x_coord, data.y_coord, data.tile_depth);
        } else {
            console.error("mapViewport nicht gefunden!");
        }

        searchInp.value = query;
        searchRes.innerHTML = '';
        search.style.display = 'none';
    });
    searchRes.appendChild(item);

}

async function searchSongs(query){
    try {
        const response = await fetch(`https://musicspace.mattisschulte.io/api/search?q=${encodeURIComponent(query)}`);
        if (!response.ok){
            throw new Error(`Fehler`);
        }
        const data = await response.json();
        console.log("API-Daten: ", data);

        return data;
    }catch (error){
        console.error("Fehler API-Aufruf", error);
    }
}



