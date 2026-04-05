/**
 * Fichier: reporting.js
 * Contient la logique JavaScript pour charger et dessiner les graphiques Chart.js.
 */

// Fonction générique pour récupérer les données API et dessiner un graphique
function fetchAndDrawChart(apiUrl, chartId, chartType, color) {
    fetch(apiUrl)
        .then(response => {
            // Vérifie si la réponse HTTP est OK (statut 200)
            if (!response.ok) {
                // Si l'API échoue (ex: 500 Internal Server Error), nous affichons l'erreur dans la console.
                console.error(`API Error for ${apiUrl}: ${response.status} ${response.statusText}`);
                throw new Error('Network response was not ok');
            }
            return response.json();
        })
        .then(data => {
            const ctx = document.getElementById(chartId);
            
            // Si le contexte n'existe pas ou s'il n'y a pas de données
            if (!ctx || data.labels.length === 0) {
                if (ctx) {
                    ctx.parentNode.innerHTML = '<p class="text-center text-muted mt-4">Aucune donnée trouvée pour le graphique.</p>';
                }
                console.warn(`Aucune donnée pour dessiner le graphique ${chartId} ou élément non trouvé.`);
                return;
            }

            // Configuration par défaut des couleurs
            let chartBackgroundColor = color || 'rgba(78, 115, 223, 0.5)';
            let chartBorderColor = color || 'rgba(78, 115, 223, 1)';
            
            if (chartType === 'doughnut' || chartType === 'pie') {
                // Couleurs différentes pour les graphiques circulaires
                chartBackgroundColor = [
                    '#4e73df', '#1cc88a', '#36b9cc', '#f6c23e', '#e74a3b'
                ];
                chartBorderColor = ['#fff', '#fff', '#fff', '#fff', '#fff'];
            }

            // Création de l'objet de configuration du graphique
            const chartConfig = {
                type: chartType,
                data: {
                    labels: data.labels,
                    datasets: [{
                        label: data.titre,
                        data: data.data,
                        backgroundColor: chartBackgroundColor,
                        borderColor: chartBorderColor,
                        borderWidth: 1,
                        // Paramètres spécifiques aux graphiques à lignes/barres
                        ...(chartType !== 'doughnut' && chartType !== 'pie' && {
                            fill: true,
                            tension: 0.3,
                            pointRadius: 3,
                            pointHoverRadius: 5,
                        })
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    legend: {
                        display: chartType !== 'doughnut',
                    },
                    // Paramètres spécifiques à l'axe (pour barres/lignes)
                    ...(chartType !== 'doughnut' && chartType !== 'pie' && {
                        scales: {
                            x: {
                                ticks: {
                                    maxTicksLimit: 10
                                }
                            },
                            y: {
                                ticks: {
                                    maxTicksLimit: 5,
                                    padding: 10,
                                    // Affichage en devises si c'est un graphique de CA
                                    callback: function(value, index, values) {
                                        if (chartId.includes('caChart') || chartId.includes('clientsChart')) {
                                            return value.toLocaleString('fr-FR', { style: 'currency', currency: 'EUR', minimumFractionDigits: 0 });
                                        }
                                        return value.toLocaleString();
                                    }
                                }
                            }
                        }
                    })
                }
            };
            
            // Dessiner le graphique
            new Chart(ctx, chartConfig);

        })
        .catch(error => {
            // Affiche l'erreur si l'API est inaccessible ou si le JSON est mal formé
            console.error('Erreur lors du chargement des données API ou du dessin du graphique:', error);
            const ctx = document.getElementById(chartId);
            if (ctx) {
                 ctx.parentNode.innerHTML = `<p class="text-center text-danger mt-4">Erreur lors du chargement des données. Veuillez vérifier la console (F12) pour plus de détails. <br> Statut : ${error.message}</p>`;
            }
        });
}

// Fonction principale pour charger tous les graphiques
function loadCharts(caUrl, clientsUrl, produitsUrl) {
    // 1. Chiffre d'Affaires Mensuel (Ligne)
    fetchAndDrawChart(caUrl, 'caChart', 'line', 'rgba(78, 115, 223, 0.5)');

    // 2. Top Clients par CA (Barres horizontales)
    fetchAndDrawChart(clientsUrl, 'clientsChart', 'bar', '#1cc88a');

    // 3. Top Produits Vendus (Beignet/Doughnut)
    fetchAndDrawChart(produitsUrl, 'produitsChart', 'doughnut');
}