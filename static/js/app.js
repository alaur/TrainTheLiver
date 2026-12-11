/**
 * app.js
 * Logique Frontend pour HepaVol (Volumétrie Hépatique IA)
 */

document.addEventListener('DOMContentLoaded', () => {
    // Éléments du DOM
    const navTabs = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');
    const slicerStatusBadge = document.getElementById('slicerStatusBadge');
    
    // Formulaire d'analyse
    const analysisForm = document.getElementById('analysisForm');
    const inputPathInput = document.getElementById('inputPath');
    const btnPickFolder = document.getElementById('btnPickFolder');
    const pathFeedback = document.getElementById('pathFeedback');
    const dropzone = document.getElementById('dropzone');

    const btnModeSingleFolder = document.getElementById('btnModeSingleFolder');
    const btnModeMultiFolder = document.getElementById('btnModeMultiFolder');
    const multiFolderContainer = document.getElementById('multiFolderContainer');
    let importMode = 'single'; // 'single' | 'multi'
    let externalArterialInfo = null;
    let externalVenousInfo = null;

    const arterialPathInput = document.getElementById('arterialPath');
    const btnPickArterialFolder = document.getElementById('btnPickArterialFolder');
    const arterialPathFeedback = document.getElementById('arterialPathFeedback');
    const dropzoneArterial = document.getElementById('dropzoneArterial');

    const portalPathInput = document.getElementById('portalPath');
    const btnPickPortalFolder = document.getElementById('btnPickPortalFolder');
    const portalPathFeedback = document.getElementById('portalPathFeedback');
    const dropzonePortal = document.getElementById('dropzonePortal');

    const venousPathInput = document.getElementById('venousPath');
    const btnPickVenousFolder = document.getElementById('btnPickVenousFolder');
    const venousPathFeedback = document.getElementById('venousPathFeedback');
    const dropzoneVenous = document.getElementById('dropzoneVenous');

    const btnStartAnalysis = document.getElementById('btnStartAnalysis');
    
    // Panneau de progression
    const executionPanel = document.getElementById('executionPanel');
    const progressBarFill = document.getElementById('progressBarFill');
    const progressPercent = document.getElementById('progressPercent');
    const progressStep = document.getElementById('progressStep');
    const terminalLogs = document.getElementById('terminalLogs');
    const btnCancelJob = document.getElementById('btnCancelJob');

    // Résultats
    const resultsTabBtn = document.querySelector('[data-tab="results"]');
    const kpiLiverVol = document.getElementById('kpiLiverVol');
    const kpiLiverVolLiters = document.getElementById('kpiLiverVolLiters');
    const kpiLiverDensity = document.getElementById('kpiLiverDensity');
    const kpiSteatosisBadge = document.getElementById('kpiSteatosisBadge');
    const kpiTheoVol = document.getElementById('kpiTheoVol');
    const kpiTheoRatio = document.getElementById('kpiTheoRatio');
    const kpiSpleenCard = document.getElementById('kpiSpleenCard');
    const kpiSpleenVol = document.getElementById('kpiSpleenVol');
    const kpiHsRatio = document.getElementById('kpiHsRatio');

    const patientDetailsTable = document.getElementById('patientDetailsTable');
    const acquisitionDetailsTable = document.getElementById('acquisitionDetailsTable');
    const sliceGallery = document.getElementById('sliceGallery');
    const btnDownloadStl = document.getElementById('btnDownloadStl');
    const btnDownloadJson = document.getElementById('btnDownloadJson');
    const btnOpenReport = document.getElementById('btnOpenReport');
    const btnGoToMpr = document.getElementById('btnGoToMpr');
    const btnOpenMprNewWindow = document.getElementById('btnOpenMprNewWindow');
    const btnMprOpenStandalone = document.getElementById('btnMprOpenStandalone');

    // Bilan de Lille & Simulateur Biométrique
    const lilleSection = document.getElementById('lilleSection');
    const lillePatientWeightDisp = document.getElementById('lillePatientWeightDisp');
    const lilleTotalBwPct = document.getElementById('lilleTotalBwPct');
    const lilleRightBwPct = document.getElementById('lilleRightBwPct');
    const badgeRightSafety = document.getElementById('badgeRightSafety');
    const lilleLeftBwPct = document.getElementById('lilleLeftBwPct');
    const badgeLeftSafety = document.getElementById('badgeLeftSafety');
    const lilleLeftLatBwPct = document.getElementById('lilleLeftLatBwPct');
    const badgeLeftLatSafety = document.getElementById('badgeLeftLatSafety');
    const quickWeight = document.getElementById('quickWeight');
    const quickHeight = document.getElementById('quickHeight');
    const quickSpleenVol = document.getElementById('quickSpleenVol');
    const btnUpdateBiometrics = document.getElementById('btnUpdateBiometrics');

    // Stéatose & Balance Hépato-Splénique
    const parenchymaSection = document.getElementById('parenchymaSection');
    const steatStatus = document.getElementById('steatStatus');
    const steatGradeBadge = document.getElementById('steatGradeBadge');
    const steatLiverHu = document.getElementById('steatLiverHu');
    const steatInfiltration = document.getElementById('steatInfiltration');
    const steatSpleenHu = document.getElementById('steatSpleenHu');
    const steatDiffHu = document.getElementById('steatDiffHu');
    const steatNoteText = document.getElementById('steatNoteText');
    const hsRatioVal = document.getElementById('hsRatioVal');
    const hsRatioBadge = document.getElementById('hsRatioBadge');
    const hsLiverVolDisp = document.getElementById('hsLiverVolDisp');
    const hsSpleenVolDisp = document.getElementById('hsSpleenVolDisp');
    const hsInterpretationText = document.getElementById('hsInterpretationText');

    // Historique
    const historyTableBody = document.getElementById('historyTableBody');

    // État local
    let currentJobId = null;
    let eventSource = null;
    let stlViewerInstance = null;
    let vesselsViewerInstance = null;
    let hepatectomyViewerInstance = null;
    let hepLoadedJobId = null;
    let hepActivePreset = 'none'; // 'none' | 'HD' | 'HD_VHM' | 'HG' | 'HG_VHM' | 'LG' | 'custom'
    let hepResectedSegments = new Set(); // Numéros de segments 1..8 retirés
    let hepResectVhm = false; // true si la VHM (hepatic_vein_middle) est retirée
    let hepToolbarInitialized = false;
    let currentResultData = null;
    let selectedSeriesUid = null;
    let selectedPortalUid = null;
    let selectedArterialUid = null;
    let selectedVenousUid = null;
    let currentDicomAudit = null;

    function escapeHtml(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // --- Navigation par Onglets ---
    navTabs.forEach(btn => {
        btn.addEventListener('click', async () => {
            const targetTab = btn.getAttribute('data-tab');
            navTabs.forEach(b => b.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            const targetContent = document.getElementById(`tab-${targetTab}`);
            if (targetContent) targetContent.classList.add('active');

            // Si aucun job n'est encore chargé en mémoire et que l'utilisateur ouvre un onglet de visualisation, charger automatiquement la dernière analyse
            if (!currentJobId && (targetTab === 'results' || targetTab === 'vessels-3d' || targetTab === 'mpr' || targetTab === 'lesion-mapping' || targetTab === 'hepatectomy')) {
                try {
                    const hRes = await fetch('/api/history');
                    const hData = await hRes.json();
                    const latest = (hData.history && hData.history.length > 0) ? hData.history[0] : null;
                    if (latest && latest.job_id) {
                        await fetchAndDisplayResults(latest.job_id, { switchTab: false });
                    }
                } catch (e) {
                    console.warn("Chargement auto dernière analyse :", e);
                }
            }

            if (targetTab === 'lesion-mapping' && currentResultData && currentResultData.advanced_liver_analysis) {
                renderAdvancedLiverDashboard(currentResultData.advanced_liver_analysis);
            }

            if (targetTab === 'hepatectomy') {
                if (!hepatectomyViewerInstance) {
                    hepatectomyViewerInstance = new MedicalSTLViewer('hepatectomyStlCanvas');
                    setupHepatectomyToolbar();
                }
                setTimeout(() => hepatectomyViewerInstance?.resize(), 60);
                setTimeout(() => hepatectomyViewerInstance?.resize(), 250);

                if (currentJobId && currentResultData) {
                    if (hepLoadedJobId !== currentJobId || !hepatectomyViewerInstance.meshes || hepatectomyViewerInstance.meshes.length === 0) {
                        initHepatectomyTab(currentJobId, currentResultData);
                    } else {
                        syncHepatectomy3DAndVolumetry();
                    }
                }
            }

            if (targetTab === 'results' && stlViewerInstance) {
                setTimeout(() => stlViewerInstance.resize(), 60);
                setTimeout(() => stlViewerInstance.resize(), 250);
            }
            if (targetTab === 'vessels-3d') {
                if (!vesselsViewerInstance) {
                    vesselsViewerInstance = new MedicalSTLViewer('vesselsStlCanvas');
                    setupTab3ViewerToolbar();
                    setupTab3AdjustmentEvents();
                }
                setTimeout(() => vesselsViewerInstance?.resize(), 60);
                setTimeout(() => vesselsViewerInstance?.resize(), 250);

                if (currentJobId && currentResultData) {
                    if (!vesselsViewerInstance.meshes || vesselsViewerInstance.meshes.length === 0) {
                        initVessels3DTab(currentJobId, currentResultData);
                    }
                }
                if (currentJobId) {
                    initRvxSliceViewer(currentJobId);
                }
            }
            if (targetTab === 'mpr' && currentJobId) {
                const mprIframe = document.getElementById('mprIframe');
                if (mprIframe && (!mprIframe.src || mprIframe.src === 'about:blank' || !mprIframe.src.includes(currentJobId))) {
                    mprIframe.src = `/mpr-viewer/${currentJobId}`;
                }
            }
            if (targetTab === 'history') {
                loadHistory();
            }
        });
    });

    // --- Diagnostic Système initial ---
    checkSystemStatus();

    // --- Configuration des Préréglages Vasculaires & Seuils HU ---
    const vesselPhasePreset = document.getElementById('vesselPhasePreset');
    const vesselHuCustomGroup = document.getElementById('vesselHuCustomGroup');
    const vesselMinHu = document.getElementById('vesselMinHu');
    const vesselMaxHu = document.getElementById('vesselMaxHu');

    if (vesselPhasePreset && vesselHuCustomGroup) {
        vesselPhasePreset.addEventListener('change', () => {
            const val = vesselPhasePreset.value;
            if (val === 'custom') {
                vesselHuCustomGroup.style.display = 'grid';
            } else {
                vesselHuCustomGroup.style.display = 'none';
                if (val === 'portal') {
                    if (vesselMinHu) vesselMinHu.value = 115;
                    if (vesselMaxHu) vesselMaxHu.value = 420;
                } else if (val === 'portal_late') {
                    if (vesselMinHu) vesselMinHu.value = 95;
                    if (vesselMaxHu) vesselMaxHu.value = 380;
                } else if (val === 'arterial') {
                    if (vesselMinHu) vesselMinHu.value = 140;
                    if (vesselMaxHu) vesselMaxHu.value = 500;
                }
            }
        });
    }

    async function checkSystemStatus() {
        try {
            const res = await fetch('/api/system-status');
            const data = await res.json();
            if (data.slicer_installed) {
                slicerStatusBadge.className = 'status-badge online';
                slicerStatusBadge.innerHTML = `<span class="pulse-dot"></span> Slicer Connecté`;
                document.getElementById('sysSlicerPath').textContent = data.slicer_path;
            } else {
                slicerStatusBadge.className = 'status-badge offline';
                slicerStatusBadge.innerHTML = `<span class="pulse-dot"></span> Slicer Non Détecté`;
                document.getElementById('sysSlicerPath').textContent = "Introuvable (/Applications/Slicer.app)";
            }
            document.getElementById('sysPythonVer').textContent = `Python ${data.python_version}`;
        } catch (err) {
            console.error("Erreur vérification système :", err);
        }
    }

    // --- Sélection Native de Dossier sur Mac ---
    // --- Sélection Native de Dossier sur Mac (Phase Portale & Phase Artérielle) ---
    btnPickFolder.addEventListener('click', async () => {
        btnPickFolder.disabled = true;
        btnPickFolder.innerHTML = `⏳ Sélection...`;
        try {
            const res = await fetch('/api/pick-folder', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ prompt: "Sélectionnez le dossier contenant les images DICOM de la Phase Portale (Requis)" })
            });
            const data = await res.json();
            if (data.success && data.path) {
                inputPathInput.value = data.path;
                validatePath(data.path, pathFeedback);
            }
        } catch (e) {
            console.error("Erreur choix dossier portale :", e);
        } finally {
            btnPickFolder.disabled = false;
            btnPickFolder.innerHTML = `📁 Parcourir...`;
        }
    });

    // --- Bascule entre Mode Dossier Unique et Mode 3 Dossiers Séparés ---
    function applyModeBtnStyle(btn, isActive) {
        if (!btn) return;
        if (isActive) {
            btn.classList.add('active');
            btn.classList.remove('btn-secondary', 'btn-primary');
            btn.style.background = '#ffffff';
            btn.style.color = '#0f172a';
            btn.style.fontWeight = '700';
            btn.style.boxShadow = '0 2px 10px rgba(255,255,255,0.2)';
        } else {
            btn.classList.remove('active', 'btn-primary');
            btn.classList.add('btn-secondary');
            btn.style.background = '';
            btn.style.color = '';
            btn.style.fontWeight = '600';
            btn.style.boxShadow = '';
        }
    }

    function setImportMode(mode) {
        importMode = mode;
        if (mode === 'multi') {
            applyModeBtnStyle(btnModeSingleFolder, false);
            applyModeBtnStyle(btnModeMultiFolder, true);
            if (dropzone) dropzone.style.display = 'none';
            if (multiFolderContainer) multiFolderContainer.style.display = 'block';
            if (portalPathInput && !portalPathInput.value.trim() && inputPathInput.value.trim()) {
                portalPathInput.value = inputPathInput.value.trim();
            }
        } else {
            applyModeBtnStyle(btnModeMultiFolder, false);
            applyModeBtnStyle(btnModeSingleFolder, true);
            if (multiFolderContainer) multiFolderContainer.style.display = 'none';
            if (dropzone) dropzone.style.display = 'block';
            if (portalPathInput && portalPathInput.value.trim() && !inputPathInput.value.trim()) {
                inputPathInput.value = portalPathInput.value.trim();
            }
        }
    }

    if (btnModeSingleFolder) btnModeSingleFolder.addEventListener('click', () => setImportMode('single'));
    if (btnModeMultiFolder) btnModeMultiFolder.addEventListener('click', () => setImportMode('multi'));

    function bindPhaseFolderInput(inputEl, pickBtn, feedbackEl, promptMsg, onSync) {
        if (pickBtn) {
            pickBtn.addEventListener('click', async (e) => {
                e.stopPropagation();
                pickBtn.disabled = true;
                pickBtn.innerHTML = `⏳ Sélection...`;
                try {
                    const res = await fetch('/api/pick-folder', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ prompt: promptMsg })
                    });
                    const data = await res.json();
                    if (data.success && data.path && inputEl) {
                        inputEl.value = data.path;
                        if (onSync) onSync(data.path);
                        validatePath(data.path, feedbackEl);
                    }
                } catch (err) {
                    console.error("Erreur choix dossier :", err);
                } finally {
                    pickBtn.disabled = false;
                    pickBtn.innerHTML = `📁 Parcourir...`;
                }
            });
        }

        if (inputEl) {
            const handleVal = () => {
                let val = inputEl.value.trim();
                if (val.startsWith('file://')) {
                    val = decodeURIComponent(val.replace(/^file:\/\//, ''));
                    inputEl.value = val;
                }
                if (onSync) onSync(val);
                if (val) validatePath(val, feedbackEl);
            };
            inputEl.addEventListener('change', handleVal);
            inputEl.addEventListener('input', handleVal);
            inputEl.addEventListener('drop', () => setTimeout(handleVal, 50));
        }
    }

    bindPhaseFolderInput(
        arterialPathInput,
        btnPickArterialFolder,
        arterialPathFeedback,
        "Sélectionnez le dossier DICOM de la Phase Artérielle (Optionnel)"
    );
    bindPhaseFolderInput(
        portalPathInput,
        btnPickPortalFolder,
        portalPathFeedback,
        "Sélectionnez le dossier DICOM de la Phase Portale (Requis)",
        (val) => { if (inputPathInput) inputPathInput.value = val; }
    );
    bindPhaseFolderInput(
        venousPathInput,
        btnPickVenousFolder,
        venousPathFeedback,
        "Sélectionnez le dossier DICOM de la Phase Tardive / Veineuse (Optionnel)"
    );

    // Validation manuelle de chemin (Dossier unique)
    const handleSingleInputVal = () => {
        let val = inputPathInput.value.trim();
        if (val.startsWith('file://')) {
            val = decodeURIComponent(val.replace(/^file:\/\//, ''));
            inputPathInput.value = val;
        }
        if (portalPathInput) portalPathInput.value = val;
        if (val) validatePath(val, pathFeedback);
    };
    inputPathInput.addEventListener('change', handleSingleInputVal);
    inputPathInput.addEventListener('input', handleSingleInputVal);
    inputPathInput.addEventListener('drop', () => setTimeout(handleSingleInputVal, 50));

    async function validatePath(path, targetFeedback = pathFeedback) {
        if (!targetFeedback) return;
        targetFeedback.innerHTML = `<span style="color: var(--text-dim); display: inline-flex; align-items: center; gap: 0.4rem;"><span class="dropzone-pulse">⏳</span> Diagnostic approfondi et contrôle de conformité DICOM...</span>`;
        try {
            const res = await fetch('/api/validate-path', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path: path })
            });
            const data = await res.json();
            
            // Affichage du retour sous le champ texte
            if (data.valid) {
                targetFeedback.innerHTML = `<span class="text-success">✓ ${escapeHtml(data.message)}</span>`;
            } else {
                targetFeedback.innerHTML = `<span class="text-danger">✗ ${escapeHtml(data.message)}</span>`;
            }

            // Étape 1 : Rendu du Panneau Complet de Diagnostic DICOM pour le dossier principal / portal
            if (data.audit && (targetFeedback === pathFeedback || targetFeedback === portalPathFeedback)) {
                renderDicomAudit(data.audit, data.valid);
            }

            // Mise à jour visuelle des badges de phase si l'utilisateur importe un dossier artériel ou tardif séparé
            if (data.valid && data.audit && (targetFeedback === arterialPathFeedback || targetFeedback === venousPathFeedback)) {
                const ctList = (data.audit.series || []).filter(s => s.modality === 'CT');
                const mainS = ctList[0] || (data.audit.series && data.audit.series[0]);
                const cnt = mainS ? (mainS.slice_count || mainS.slices_count || 0) : (data.audit.summary?.valid_dicom_files || 0);
                const thickVal = mainS && (mainS.thickness || mainS.thickness_mm);
                const thick = thickVal ? `${Number(thickVal).toFixed(2)} mm` : '--';
                const desc = (mainS && mainS.description) ? mainS.description : 'Série CT dédiée';
                const extObj = { cnt, thick, desc };

                if (targetFeedback === arterialPathFeedback) {
                    externalArterialInfo = extObj;
                } else if (targetFeedback === venousPathFeedback) {
                    externalVenousInfo = extObj;
                }
                if (currentDicomAudit) {
                    renderDicomAudit(currentDicomAudit, true);
                } else {
                    if (targetFeedback === arterialPathFeedback) {
                        const bArt = document.getElementById('badgeArterialStatus');
                        const iArt = document.getElementById('infoArterial');
                        if (bArt) { bArt.className = 'phase-pill pill-success'; bArt.textContent = '✓ Dossier Artériel Prêt'; }
                        if (iArt) iArt.textContent = `${cnt} coupes • ${thick} (Dossier séparé)`;
                    } else if (targetFeedback === venousPathFeedback) {
                        const bVen = document.getElementById('badgeVenousStatus');
                        const iVen = document.getElementById('infoVenous');
                        if (bVen) { bVen.className = 'phase-pill pill-success'; bVen.textContent = '✓ Dossier Tardif Prêt'; }
                        if (iVen) iVen.textContent = `${cnt} coupes • ${thick} (Dossier séparé)`;
                    }
                }
            }

            // Mode 1-Clic Direct : uniquement en mode dossier unique (jamais en mode 3 dossiers séparés)
            if (data.valid && importMode !== 'multi' && targetFeedback === pathFeedback) {
                const chkAuto = document.getElementById('chkAutoStart');
                if (chkAuto && chkAuto.checked) {
                    setTimeout(() => {
                        analysisForm.requestSubmit();
                    }, 400);
                }
            }
        } catch (e) {
            console.error("Erreur lors de validatePath :", e);
            targetFeedback.innerHTML = `<span class="text-danger">Erreur de connexion au serveur d'analyse DICOM.</span>`;
        }
    }

    function renderDicomAudit(audit, isValid) {
        if (!audit) return;
        currentDicomAudit = audit;

        const auditSection = document.getElementById('dicomAuditSection');
        if (!auditSection) return;
        auditSection.style.display = 'block';

        // 1. Badge d'étape 1 & Bannière de Verdict
        const step1Badge = document.getElementById('step1Badge');
        const step1StatusBadge = document.getElementById('step1StatusBadge');
        const banner = document.getElementById('auditVerdictBanner');
        const verdictIcon = document.getElementById('auditVerdictIcon');
        const verdictTitle = document.getElementById('auditVerdictTitle');
        const scoreBadge = document.getElementById('auditScoreBadge');
        const modalityBadge = document.getElementById('auditModalityBadge');
        const verdictMsg = document.getElementById('auditVerdictMessage');

        const verdictObj = audit.verdict || {};
        let verdict = 'success';
        if (typeof audit.verdict === 'string') {
            verdict = audit.verdict;
        } else if (verdictObj.status) {
            verdict = verdictObj.status === 'CONFORME' ? 'success' : (verdictObj.status === 'ATTENTION' ? 'warning' : 'danger');
        } else if (!isValid) {
            verdict = 'danger';
        }
        
        banner.className = `audit-banner ${verdict}`;
        if (verdict === 'success') {
            verdictIcon.textContent = '✓';
            if (step1Badge) step1Badge.classList.add('completed');
            if (step1StatusBadge) {
                step1StatusBadge.className = 'badge badge-success';
                step1StatusBadge.textContent = 'Conforme & Prêt';
            }
        } else if (verdict === 'warning') {
            verdictIcon.textContent = '⚠️';
            if (step1Badge) step1Badge.classList.remove('completed');
            if (step1StatusBadge) {
                step1StatusBadge.className = 'badge badge-warning';
                step1StatusBadge.textContent = 'Conforme avec Avertissements';
            }
        } else {
            verdictIcon.textContent = '❌';
            if (step1Badge) step1Badge.classList.remove('completed');
            if (step1StatusBadge) {
                step1StatusBadge.className = 'badge badge-danger';
                step1StatusBadge.textContent = 'Non Conforme';
            }
        }

        if (verdictTitle) verdictTitle.textContent = verdictObj.headline || audit.verdict_title || (isValid ? "Examen DICOM Conforme & Prêt" : "Dossier Non Conforme");
        if (verdictMsg) verdictMsg.textContent = verdictObj.action_message || audit.verdict_message || "";

        const score = verdictObj.score_percent !== undefined ? verdictObj.score_percent : (audit.compliance_score !== undefined ? audit.compliance_score : (isValid ? 100 : 20));
        if (scoreBadge) {
            scoreBadge.textContent = `Score ${score}%`;
            scoreBadge.className = `badge ${score >= 80 ? 'badge-success' : (score >= 50 ? 'badge-warning' : 'badge-danger')}`;
        }

        // Modalité
        if (modalityBadge) {
            const pMod = audit.patient?.modality || (audit.series && (audit.series[0]?.modality)) || "CT";
            modalityBadge.textContent = pMod === 'CT' ? 'Scanner CT (Tomodensitométrie)' : `Modalité : ${pMod}`;
            modalityBadge.className = pMod === 'CT' ? 'badge badge-primary' : 'badge badge-warning';
        }

        // 2. Statistiques Rapides
        const statTotal = document.getElementById('statTotalFiles');
        const statValid = document.getElementById('statValidFiles');
        const statDicomdir = document.getElementById('statDicomdir');
        const statExt = document.getElementById('statExtensions');
        const statSeries = document.getElementById('statSeriesCount');

        if (statTotal) statTotal.textContent = audit.total_files || 0;
        if (statValid) statValid.textContent = audit.valid_dicom_count !== undefined ? audit.valid_dicom_count : (audit.total_files || 0);
        
        if (statDicomdir) {
            const ddir = audit.dicomdir || {};
            if (ddir.has_file || ddir.has_dir || ddir.found) {
                const dirType = ddir.has_dir || ddir.type === 'directory' ? 'Dossier' : 'Fichier';
                statDicomdir.textContent = `✓ Présent (${dirType})`;
                statDicomdir.className = 'stat-val text-success';
            } else {
                statDicomdir.textContent = `Standard direct (Sans DICOMDIR)`;
                statDicomdir.className = 'stat-val text-muted';
            }
        }

        if (statExt) {
            const ext = audit.ext_counts || audit.extensions || {};
            const parts = [];
            if (ext['.dcm']) parts.push(`${ext['.dcm']} .dcm`);
            if (ext['.ima']) parts.push(`${ext['.ima']} .ima`);
            if (ext['none']) parts.push(`${ext['none']} natifs PACS`);
            if (ext['volume']) parts.push(`${ext['volume']} volume 3D`);
            if (ext['non_dicom']) parts.push(`${ext['non_dicom']} exclu(s)`);
            statExt.textContent = parts.length > 0 ? parts.join(', ') : 'Format standard';
        }

        if (statSeries) {
            const count = audit.series ? audit.series.length : 0;
            statSeries.textContent = `${count} série${count > 1 ? 's' : ''}`;
        }

        // 3. Rendu de la Checklist en 6 Points Cliniques & Techniques
        const checklistGrid = document.getElementById('auditChecklistGrid');
        if (checklistGrid && Array.isArray(audit.checklist)) {
            checklistGrid.innerHTML = audit.checklist.map(item => {
                const status = item.status || 'info';
                const icon = item.icon || (status === 'success' ? '✓' : (status === 'warning' ? '⚠️' : (status === 'danger' ? '❌' : 'ℹ️')));
                const detailText = item.summary || item.detail || item.details || '';
                return `
                    <div class="checklist-item status-${escapeHtml(status)}">
                        <div class="checklist-item-header">
                            <div class="checklist-item-title">
                                <span>${icon}</span>
                                <span>${escapeHtml(item.title)}</span>
                            </div>
                            <span class="badge-status ${escapeHtml(status)}">${escapeHtml(item.badge || '')}</span>
                        </div>
                        <div class="checklist-item-desc">${escapeHtml(detailText)}</div>
                    </div>
                `;
            }).join('');
        }

        // 3.5. Rendu du Module Protocole Triphasique & Reconstructions Vasculaires (Artères & Portes)
        renderTriphasicSection(audit);

        // 4. Rendu de l'Explorateur & Sélecteur des Séries DICOM
        const seriesContainer = document.getElementById('seriesListContainer');
        const selectedBadge = document.getElementById('selectedSeriesBadge');
        if (seriesContainer && Array.isArray(audit.series) && audit.series.length > 0) {
            // Identifier la série recommandée
            let defaultSeries = audit.series.find(s => s.recommended) || audit.series[0];
            selectedSeriesUid = defaultSeries.series_uid || defaultSeries.uid;
            selectedPortalUid = selectedSeriesUid;

            const nSlices = defaultSeries.slice_count || defaultSeries.slices_count || 0;
            if (selectedBadge) {
                selectedBadge.textContent = `Série #${defaultSeries.series_number || '1'} (${nSlices} coupes)`;
            }

            let tableHtml = `
                <table class="series-table">
                    <thead>
                        <tr>
                            <th style="width: 45px; text-align: center;">Choix</th>
                            <th style="width: 75px;">N° Série</th>
                            <th>Description & Phase</th>
                            <th style="width: 60px;">Mod.</th>
                            <th style="width: 85px; text-align: right;">Coupes</th>
                            <th style="width: 95px; text-align: right;">Épaisseur</th>
                            <th style="width: 105px;">Continuité 3D</th>
                            <th style="width: 140px; text-align: center;">Recommandation</th>
                        </tr>
                    </thead>
                    <tbody>
            `;

            tableHtml += audit.series.map(s => {
                const sUid = s.series_uid || s.uid || '';
                const isSelected = sUid === selectedSeriesUid;
                const isRec = Boolean(s.recommended);
                const sCount = s.slice_count !== undefined ? s.slice_count : (s.slices_count || 0);
                const sThick = s.thickness !== undefined ? s.thickness : s.thickness_mm;
                
                let phaseBadge = '<span class="badge" style="font-size: 0.68rem; background: rgba(255, 255, 255, 0.08); color: var(--text-dim);">Standard</span>';
                if (s.phase === 'portal') {
                    phaseBadge = '<span class="badge badge-success" style="font-size: 0.68rem;">Temps Portal</span>';
                } else if (s.phase === 'arterial') {
                    phaseBadge = '<span class="badge badge-primary" style="font-size: 0.68rem;">Temps Artériel</span>';
                } else if (s.phase === 'scout') {
                    phaseBadge = '<span class="badge" style="font-size: 0.68rem; background: rgba(148, 163, 184, 0.2); color: #cbd5e1;">Scout / Repère</span>';
                }

                const isRegular = s.z_spacing_regular !== undefined ? s.z_spacing_regular : (s.z_continuity === 'regular');
                const zBadge = isRegular
                    ? '<span style="color: #34d399; font-size: 0.75rem; font-weight: 600;">✓ Régulière</span>'
                    : '<span style="color: #fbbf24; font-size: 0.75rem; font-weight: 600;">⚠️ Variable</span>';

                const recBadge = isRec
                    ? `<span class="badge-gold">★ Recommandée</span>`
                    : `<span style="font-size: 0.72rem; color: var(--text-dim);">${sCount > 1 ? 'Volume alternatif' : 'Non volumique'}</span>`;

                const thickText = sThick ? `${Number(sThick).toFixed(2)} mm` : '--';

                return `
                    <tr class="series-row ${isSelected ? 'selected' : ''} ${isRec ? 'recommended' : ''}" data-uid="${escapeHtml(sUid)}">
                        <td style="text-align: center;">
                            <input type="radio" name="dicomSeriesRadio" value="${escapeHtml(sUid)}" ${isSelected ? 'checked' : ''} style="accent-color: var(--primary); cursor: pointer;">
                        </td>
                        <td style="font-weight: 700; color: #fff;">#${escapeHtml(s.series_number || '1')}</td>
                        <td>
                            <div style="font-weight: 600; color: #fff; display: flex; align-items: center; gap: 0.45rem;">
                                <span>${escapeHtml(s.description || 'Série sans description')}</span>
                                ${phaseBadge}
                            </div>
                            <div style="font-size: 0.7rem; color: var(--text-dim); font-family: monospace; margin-top: 0.15rem;">
                                UID: ${escapeHtml(sUid.length > 36 ? sUid.slice(0, 36) + '...' : sUid)}
                            </div>
                        </td>
                        <td><span class="badge badge-secondary" style="font-size: 0.7rem;">${escapeHtml(s.modality || 'CT')}</span></td>
                        <td style="text-align: right; font-weight: 700; color: var(--primary);">${sCount}</td>
                        <td style="text-align: right; color: var(--text-muted);">${thickText}</td>
                        <td>${zBadge}</td>
                        <td style="text-align: center;">${recBadge}</td>
                    </tr>
                `;
            }).join('');

            tableHtml += `</tbody></table>`;
            seriesContainer.innerHTML = tableHtml;

            // Ajout des listeners sur les lignes et boutons radios
            const rows = seriesContainer.querySelectorAll('.series-row');
            rows.forEach(row => {
                row.addEventListener('click', () => {
                    const uid = row.getAttribute('data-uid');
                    if (!uid) return;
                    selectedSeriesUid = uid;
                    selectedPortalUid = uid;
                    const radio = row.querySelector('input[type="radio"]');
                    if (radio) radio.checked = true;

                    rows.forEach(r => r.classList.remove('selected'));
                    row.classList.add('selected');

                    const sObj = audit.series.find(s => (s.series_uid || s.uid) === uid);
                    if (selectedBadge && sObj) {
                        const cnt = sObj.slice_count || sObj.slices_count || 0;
                        selectedBadge.textContent = `Série #${sObj.series_number || '1'} (${cnt} coupes)`;
                    }

                    // Synchroniser avec le sélecteur de Phase Portale
                    const selPort = document.getElementById('selSeriesPortal');
                    if (selPort && selPort.value !== uid) {
                        selPort.value = uid;
                        selPort.dispatchEvent(new Event('change'));
                    }
                });
            });
        }

        // 5. Remplissage des données biométriques patient
        if (audit.patient) {
            const p = audit.patient;
            const wInput = document.getElementById('patientWeight');
            const hInput = document.getElementById('patientHeight');
            const sInput = document.getElementById('patientSex');

            if (p.patient_weight && wInput && !wInput.value) wInput.value = p.patient_weight;
            if (p.patient_height && hInput && !hInput.value) hInput.value = p.patient_height;
            if (p.patient_sex && sInput) sInput.value = p.patient_sex;
        }

        // 6. Gestion du bouton de validation Étape 1 -> Étape 2
        const btnConfirm = document.getElementById('btnConfirmStep1');
        const step2Sec = document.getElementById('step2Section');
        if (btnConfirm) {
            if (!isValid) {
                btnConfirm.disabled = true;
                btnConfirm.innerHTML = `<span>❌</span> Dossier Non Exploitable`;
                btnConfirm.className = 'btn btn-secondary';
            } else {
                btnConfirm.disabled = false;
                btnConfirm.innerHTML = `<span>✓</span> Valider & Passer à l'Étape 2 →`;
                btnConfirm.className = 'btn btn-primary';
                btnConfirm.onclick = () => {
                    if (step2Sec) {
                        step2Sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        step2Sec.style.transition = 'box-shadow 0.4s ease';
                        step2Sec.style.boxShadow = '0 0 20px rgba(56, 189, 248, 0.4)';
                        setTimeout(() => {
                            step2Sec.style.boxShadow = '';
                        }, 1200);
                    }
                };
            }
        }
    }

    function renderTriphasicSection(audit) {
        const mp = audit.multiphase || {};
        const triSection = document.getElementById('auditTriphasicSection');
        if (!triSection) return;

        const badgeOverall = document.getElementById('triphasicStatusBadge');
        if (badgeOverall) {
            badgeOverall.className = `badge ${mp.badge_class || 'badge-primary'}`;
            const count = mp.detected_phases_count || 0;
            if (mp.complete_triphasic) {
                badgeOverall.textContent = '🌟 Triphasique Complet (3/3)';
            } else if (mp.biphasic_art_portal) {
                badgeOverall.textContent = '⚡ Biphasique (Artérielle + Portale)';
            } else if (count > 0) {
                badgeOverall.textContent = `${count}/3 Phase(s) Détectée(s)`;
            } else {
                badgeOverall.textContent = 'Scanner Standard';
            }
        }

        const selArt = document.getElementById('selSeriesArterial');
        const selPort = document.getElementById('selSeriesPortal');
        const selVen = document.getElementById('selSeriesVenous');

        const badgeArt = document.getElementById('badgeArterialStatus');
        const badgePort = document.getElementById('badgePortalStatus');
        const badgeVen = document.getElementById('badgeVenousStatus');

        const infoArt = document.getElementById('infoArterial');
        const infoPort = document.getElementById('infoPortal');
        const infoVen = document.getElementById('infoVenous');

        const seriesList = audit.series || [];
        const ctSeries = seriesList.filter(s => s.modality === 'CT' && (s.slice_count || s.slices_count || 0) >= 10);

        // Construction des options pour les sélecteurs de phases
        const buildOptions = (selectedUid, allowNoneText = null) => {
            let html = '';
            if (allowNoneText) {
                html += `<option value="" ${!selectedUid ? 'selected' : ''}>${allowNoneText}</option>`;
            }
            ctSeries.forEach(s => {
                const uid = s.series_uid || s.uid;
                const isSel = (uid === selectedUid);
                const cnt = s.slice_count || s.slices_count || 0;
                const thick = s.thickness || s.thickness_mm ? `${Number(s.thickness || s.thickness_mm).toFixed(1)}mm` : '--';
                const desc = s.description || `Série #${s.series_number || '1'}`;
                html += `<option value="${escapeHtml(uid)}" ${isSel ? 'selected' : ''}>#${s.series_number || '1'} : ${escapeHtml(desc)} (${cnt} coupes, ${thick})</option>`;
            });
            return html;
        };

        const hasExtArt = (importMode === 'multi' && externalArterialInfo && arterialPathInput && arterialPathInput.value.trim());
        const hasExtVen = (importMode === 'multi' && externalVenousInfo && venousPathInput && venousPathInput.value.trim());

        selectedArterialUid = mp.arterial_series_uid || null;
        selectedPortalUid = mp.portal_series_uid || selectedSeriesUid || (ctSeries[0] ? (ctSeries[0].series_uid || ctSeries[0].uid) : null);
        selectedVenousUid = mp.venous_series_uid || null;

        if (selArt) {
            let artHtml = buildOptions(selectedArterialUid, hasExtArt ? null : "⚠️ Aucune (Mode assisté sur phase portale)");
            if (hasExtArt) {
                artHtml = `<option value="__external_arterial__" selected>📂 Dossier séparé : ${escapeHtml(externalArterialInfo.desc)} (${externalArterialInfo.cnt} coupes, ${externalArterialInfo.thick})</option>` + artHtml;
            }
            selArt.innerHTML = artHtml;
            selArt.onchange = () => {
                selectedArterialUid = (selArt.value && selArt.value !== '__external_arterial__') ? selArt.value : null;
                updateTriphasicUI();
            };
        }

        if (selPort) {
            selPort.innerHTML = buildOptions(selectedPortalUid, null);
            selPort.onchange = () => {
                selectedPortalUid = selPort.value || null;
                selectedSeriesUid = selectedPortalUid;
                // Cocher la radio correspondante dans la table des séries
                const radio = document.querySelector(`input[name="dicomSeriesRadio"][value="${selectedPortalUid}"]`);
                if (radio) {
                    radio.checked = true;
                    document.querySelectorAll('.series-row').forEach(r => r.classList.remove('selected'));
                    radio.closest('.series-row')?.classList.add('selected');
                }
                updateTriphasicUI();
            };
        }

        if (selVen) {
            let venHtml = buildOptions(selectedVenousUid, hasExtVen ? null : "ℹ️ Déduite de la Phase Portale (Prior VPA)");
            if (hasExtVen) {
                venHtml = `<option value="__external_venous__" selected>📂 Dossier séparé : ${escapeHtml(externalVenousInfo.desc)} (${externalVenousInfo.cnt} coupes, ${externalVenousInfo.thick})</option>` + venHtml;
            }
            selVen.innerHTML = venHtml;
            selVen.onchange = () => {
                selectedVenousUid = (selVen.value && selVen.value !== '__external_venous__') ? selVen.value : null;
                updateTriphasicUI();
            };
        }

        function updateTriphasicUI() {
            const extArtActive = hasExtArt && selArt && selArt.value === '__external_arterial__';
            const extVenActive = hasExtVen && selVen && selVen.value === '__external_venous__';

            // 1. Phase Artérielle
            const artSeries = seriesList.find(s => (s.series_uid || s.uid) === selectedArterialUid);
            if (badgeArt) {
                if (extArtActive || artSeries) {
                    badgeArt.className = 'phase-pill pill-success';
                    badgeArt.textContent = extArtActive ? '✓ Active (Dossier séparé)' : '✓ Active';
                } else {
                    badgeArt.className = 'phase-pill pill-warning';
                    badgeArt.textContent = '⚠️ Mode Assisté';
                }
            }
            if (infoArt) {
                if (extArtActive) {
                    infoArt.textContent = `${externalArterialInfo.cnt} coupes • ${externalArterialInfo.thick} (Dossier séparé)`;
                } else if (artSeries) {
                    const cnt = artSeries.slice_count || artSeries.slices_count;
                    const thick = artSeries.thickness || artSeries.thickness_mm;
                    infoArt.textContent = `${cnt} coupes • ${thick ? Number(thick).toFixed(2) + ' mm' : '--'}`;
                } else {
                    infoArt.textContent = 'Axe artériel hilaire déduit de la phase portale';
                }
            }

            // 2. Phase Portale
            const portSeries = seriesList.find(s => (s.series_uid || s.uid) === selectedPortalUid);
            if (badgePort) {
                if (portSeries) {
                    badgePort.className = 'phase-pill pill-success';
                    badgePort.textContent = '✓ Active (Volumétrie)';
                } else {
                    badgePort.className = 'phase-pill pill-warning';
                    badgePort.textContent = '⚠️ Requise';
                }
            }
            if (infoPort && portSeries) {
                const cnt = portSeries.slice_count || portSeries.slices_count;
                const thick = portSeries.thickness || portSeries.thickness_mm;
                infoPort.textContent = `${cnt} coupes • ${thick ? Number(thick).toFixed(2) + ' mm' : '--'}`;
            }

            // 3. Phase Veineuse
            const venSeries = seriesList.find(s => (s.series_uid || s.uid) === selectedVenousUid);
            if (badgeVen) {
                if (extVenActive || venSeries) {
                    badgeVen.className = 'phase-pill pill-success';
                    badgeVen.textContent = extVenActive ? '✓ Phase Dédiée (Dossier séparé)' : '✓ Phase Dédiée';
                } else {
                    badgeVen.className = 'phase-pill pill-info';
                    badgeVen.textContent = 'ℹ️ Déduite de la Phase Portale';
                }
            }
            if (infoVen) {
                if (extVenActive) {
                    infoVen.textContent = `${externalVenousInfo.cnt} coupes • ${externalVenousInfo.thick} (Dossier séparé)`;
                } else if (venSeries) {
                    const cnt = venSeries.slice_count || venSeries.slices_count;
                    const thick = venSeries.thickness || venSeries.thickness_mm;
                    infoVen.textContent = `${cnt} coupes • ${thick ? Number(thick).toFixed(2) + ' mm' : '--'}`;
                } else {
                    infoVen.textContent = 'Drainage sus-hépatique extrait par prior VPA';
                }
            }

            // Mise à jour du badge global Triphasique
            if (badgeOverall) {
                const hasA = !!(extArtActive || selectedArterialUid);
                const hasP = !!selectedPortalUid;
                const hasV = !!(extVenActive || selectedVenousUid);
                const nPhases = (hasA ? 1 : 0) + (hasP ? 1 : 0) + (hasV ? 1 : 0);
                if (hasA && hasP && hasV) {
                    badgeOverall.className = 'badge badge-success';
                    badgeOverall.textContent = '🌟 Triphasique Complet (3/3)';
                } else if (hasA && hasP) {
                    badgeOverall.className = 'badge badge-success';
                    badgeOverall.textContent = '⚡ Biphasique (Artérielle + Portale)';
                } else if (nPhases > 0) {
                    badgeOverall.className = 'badge badge-primary';
                    badgeOverall.textContent = `${nPhases}/3 Phase(s) Détectée(s)`;
                }
            }

            // 4. Barre de Reconstructibilité Vasculaire
            const rArtBadge = document.getElementById('readinessArteryBadge');
            const rArtSub = document.getElementById('readinessArterySub');
            if (rArtBadge && rArtSub) {
                if (extArtActive || selectedArterialUid) {
                    rArtBadge.className = 'badge badge-success';
                    rArtBadge.textContent = 'Haute Définition';
                    rArtSub.textContent = 'Reconstruction 3D complète artère hépatique & cœliaque';
                } else {
                    rArtBadge.className = 'badge badge-info';
                    rArtBadge.textContent = 'Mode Assisté';
                    rArtSub.textContent = 'Extraction hilaire sur le rehaussement portal';
                }
            }

            const rPortBadge = document.getElementById('readinessPortalBadge');
            const rPortSub = document.getElementById('readinessPortalSub');
            if (rPortBadge && rPortSub) {
                if (selectedPortalUid) {
                    rPortBadge.className = 'badge badge-success';
                    rPortBadge.textContent = 'Haute Définition';
                    rPortSub.textContent = 'Segmentation tronc porte et branches Couinaud';
                } else {
                    rPortBadge.className = 'badge badge-danger';
                    rPortBadge.textContent = 'Manquante';
                    rPortSub.textContent = 'Veuillez sélectionner la série parenchymateuse';
                }
            }

            const rVenBadge = document.getElementById('readinessVeinsBadge');
            const rVenSub = document.getElementById('readinessVeinsSub');
            if (rVenBadge && rVenSub) {
                if (extVenActive || selectedVenousUid) {
                    rVenBadge.className = 'badge badge-success';
                    rVenBadge.textContent = 'Phase Dédiée';
                    rVenSub.textContent = 'Drainage VSH et VCI optimisé sur phase tardive';
                } else {
                    rVenBadge.className = 'badge badge-info';
                    rVenBadge.textContent = 'Séparation Active';
                    rVenSub.textContent = 'Découplage topologique VPA sur phase portale';
                }
            }
        }

        updateTriphasicUI();
    }

    // Récupération récursive de tous les fichiers à partir de l'objet DataTransfer
    async function getAllFilesFromDataTransfer(dataTransfer) {
        const files = [];
        const items = dataTransfer.items;
        
        if (items && items.length > 0 && items[0].webkitGetAsEntry) {
            const queue = [];
            for (let i = 0; i < items.length; i++) {
                const entry = items[i].webkitGetAsEntry();
                if (entry) queue.push(entry);
            }

            while (queue.length > 0) {
                const entry = queue.shift();
                if (entry.isFile) {
                    const file = await new Promise(resolve => entry.file(resolve, () => resolve(null)));
                    if (file && !file.name.startsWith('.') && file.name !== 'Icon\r') {
                        files.push(file);
                    }
                } else if (entry.isDirectory) {
                    const dirReader = entry.createReader();
                    const entries = await new Promise(resolve => {
                        const result = [];
                        function readBatch() {
                            dirReader.readEntries(batch => {
                                if (!batch || batch.length === 0) {
                                    resolve(result);
                                } else {
                                    result.push(...batch);
                                    readBatch();
                                }
                            }, () => resolve(result));
                        }
                        readBatch();
                    });
                    for (const subEntry of entries) {
                        queue.push(subEntry);
                    }
                }
            }
        } else if (dataTransfer.files && dataTransfer.files.length > 0) {
            for (let i = 0; i < dataTransfer.files.length; i++) {
                const file = dataTransfer.files[i];
                if (!file.name.startsWith('.')) {
                    files.push(file);
                }
            }
        }
        return files;
    }

    // Gestionnaire générique de zone de glisser-déposer
    function setupGenericDropzone(dzEl, inputEl, feedbackEl, iconId, titleId, subId, defaultTitle, pickBtn) {
        if (!dzEl) return;

        function resetUI() {
            dzEl.classList.remove('dragover', 'loading');
            const iconEl = document.getElementById(iconId);
            const titleEl = document.getElementById(titleId);
            const subEl = document.getElementById(subId);
            if (iconEl) {
                iconEl.className = 'dropzone-icon';
                iconEl.textContent = '📥';
            }
            if (titleEl) titleEl.textContent = defaultTitle;
            if (subEl) subEl.innerHTML = 'ou cliquez pour parcourir dans le Finder';
        }

        dzEl.addEventListener('dragover', (e) => {
            e.preventDefault();
            dzEl.classList.add('dragover');
        });

        dzEl.addEventListener('dragleave', () => {
            dzEl.classList.remove('dragover');
        });

        dzEl.addEventListener('drop', async (e) => {
            e.preventDefault();
            e.stopPropagation();
            dzEl.classList.remove('dragover');

            if (dzEl.classList.contains('loading')) return;

            let droppedText = e.dataTransfer.getData('text/uri-list') || e.dataTransfer.getData('text/plain') || '';
            if (droppedText) {
                let clean = droppedText.trim();
                if (clean.startsWith('file://')) {
                    clean = decodeURIComponent(clean.replace(/^file:\/\//, ''));
                }
                if (clean.startsWith('/') && !clean.includes('\n')) {
                    inputEl.value = clean;
                    await validatePath(clean, feedbackEl);
                    return;
                }
            }

            let topName = '';
            if (e.dataTransfer.items && e.dataTransfer.items.length > 0 && e.dataTransfer.items[0].webkitGetAsEntry) {
                const entry = e.dataTransfer.items[0].webkitGetAsEntry();
                if (entry) topName = entry.name;
            } else if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                topName = e.dataTransfer.files[0].name;
            }

            const iconEl = document.getElementById(iconId);
            const titleEl = document.getElementById(titleId);
            const subEl = document.getElementById(subId);

            if (topName) {
                dzEl.classList.add('loading');
                if (iconEl) {
                    iconEl.className = 'dropzone-icon dropzone-pulse';
                    iconEl.textContent = '🔍';
                }
                if (titleEl) titleEl.textContent = `Localisation de "${topName}" sur votre Mac...`;
                if (subEl) subEl.textContent = 'Vérification des dossiers...';

                try {
                    const locRes = await fetch('/api/locate-folder', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ name: topName })
                    });
                    const locData = await locRes.json();
                    if (locData.found && locData.path) {
                        inputEl.value = locData.path;
                        resetUI();
                        await validatePath(locData.path, feedbackEl);
                        return;
                    }
                } catch (locErr) {
                    console.warn("Recherche locale non disponible :", locErr);
                }
            }

            dzEl.classList.add('loading');
            if (iconEl) {
                iconEl.className = 'dropzone-icon dropzone-pulse';
                iconEl.textContent = '⏳';
            }
            if (titleEl) titleEl.textContent = 'Lecture du dossier déposé...';
            if (subEl) subEl.textContent = 'Analyse des coupes DICOM...';

            try {
                const files = await getAllFilesFromDataTransfer(e.dataTransfer);
                if (files.length === 0) {
                    resetUI();
                    alert("Aucun fichier lisible détecté.");
                    return;
                }

                if (subEl) subEl.textContent = `Importation rapide de ${files.length} fichier(s)...`;
                const formData = new FormData();
                const safeFolderName = topName ? topName.replace(/[^a-zA-Z0-9_\-\.]/g, '_') : 'dicom_upload';
                formData.append('folder_name', safeFolderName);
                for (const file of files) {
                    formData.append('files', file);
                }

                const uploadRes = await fetch('/api/upload', {
                    method: 'POST',
                    body: formData
                });
                const uploadData = await uploadRes.json();
                resetUI();

                if (uploadData.success && uploadData.path) {
                    inputEl.value = uploadData.path;
                    await validatePath(uploadData.path, feedbackEl);
                } else {
                    alert(uploadData.error || uploadData.detail || "Impossible d'importer les fichiers déposés.");
                }
            } catch (dropErr) {
                console.error("Erreur glisser-déposer :", dropErr);
                resetUI();
                alert("Erreur lors du traitement du glisser-déposer : " + dropErr.message);
            }
        });

        dzEl.addEventListener('click', () => {
            if (!dzEl.classList.contains('loading') && pickBtn) {
                pickBtn.click();
            }
        });
    }

    setupGenericDropzone(dropzone, inputPathInput, pathFeedback, 'dropzoneIcon', 'dropzoneTitle', 'dropzoneSubtitle', 'Glissez le dossier DICOM ici', btnPickFolder);
    if (dropzoneArterial && arterialPathInput) {
        setupGenericDropzone(dropzoneArterial, arterialPathInput, arterialPathFeedback, 'dropzoneArterialIcon', 'dropzoneArterialTitle', 'dropzoneArterialSubtitle', 'Artère hépatique & tronc cœliaque (Optionnel)', btnPickArterialFolder);
    }
    if (dropzonePortal && portalPathInput) {
        setupGenericDropzone(dropzonePortal, portalPathInput, portalPathFeedback, 'dropzonePortalIcon', 'dropzonePortalTitle', 'dropzonePortalSubtitle', 'Volumétrie hépatique & veine porte', btnPickPortalFolder);
    }
    if (dropzoneVenous && venousPathInput) {
        setupGenericDropzone(dropzoneVenous, venousPathInput, venousPathFeedback, 'dropzoneVenousIcon', 'dropzoneVenousTitle', 'dropzoneVenousSubtitle', 'Veines sus-hépatiques & VCI (Optionnel)', btnPickVenousFolder);
    }

    // --- Lancement de l'Analyse ---
    analysisForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const portalVal = (importMode === 'multi' && portalPathInput && portalPathInput.value.trim())
            ? portalPathInput.value.trim()
            : inputPathInput.value.trim();
        const inputPath = portalVal || (portalPathInput ? portalPathInput.value.trim() : '');
        const arterialPath = (importMode === 'multi' && arterialPathInput && arterialPathInput.value.trim())
            ? arterialPathInput.value.trim()
            : null;
        const venousPath = (importMode === 'multi' && venousPathInput && venousPathInput.value.trim())
            ? venousPathInput.value.trim()
            : null;

        if (!inputPath) {
            alert("Veuillez sélectionner ou saisir le chemin du dossier DICOM (Phase Portale requise).");
            return;
        }

        const useFast = document.getElementById('modeFast')?.checked || false;
        const targetOrgans = ["liver", "spleen"];
        // Étape 1 : Volumétrie uniquement (foie + segments Couinaud I-VIII + rate).
        // Aucune reconstruction vasculaire automatique : elle sera faite dans l'Onglet 4 (moteurs IA ou From scratch).
        const reconstructVessels = false;
        const segmentationTask = "liver_segments";

        const extractIvc = document.getElementById('chkExtractIVC')?.checked ?? true;
        const separateVessels = document.getElementById('chkSeparateVessels')?.checked ?? true;
        const vesselPreset = document.getElementById('vesselPhasePreset')?.value || 'auto';
        let vesselMinHuVal = null;
        let vesselMaxHuVal = null;

        if (vesselPreset === 'portal') {
            vesselMinHuVal = 115;
            vesselMaxHuVal = 420;
        } else if (vesselPreset === 'portal_late') {
            vesselMinHuVal = 95;
            vesselMaxHuVal = 380;
        } else if (vesselPreset === 'arterial') {
            vesselMinHuVal = 140;
            vesselMaxHuVal = 500;
        } else if (vesselPreset === 'custom') {
            vesselMinHuVal = parseFloat(document.getElementById('vesselMinHu')?.value) || 110;
            vesselMaxHuVal = parseFloat(document.getElementById('vesselMaxHu')?.value) || 420;
        }

        const vascularEngine = document.getElementById('selVascularEngine')?.value || 'hybrid';
        const vesselnessFilter = document.getElementById('vesselFilterSelect')?.value || 'frangi';

        const weight = parseFloat(document.getElementById('patientWeight')?.value) || null;
        const height = parseFloat(document.getElementById('patientHeight')?.value) || null;
        const sex = document.getElementById('patientSex')?.value || "M";

        btnStartAnalysis.disabled = true;
        btnStartAnalysis.innerHTML = `⏳ Démarrage...`;

        // Affichage panneau d'exécution
        executionPanel.style.display = 'block';
        terminalLogs.innerHTML = '';
        progressBarFill.style.width = '0%';
        progressPercent.textContent = '0%';
        progressStep.textContent = 'Initialisation de 3D Slicer...';

        try {
            const res = await fetch('/api/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    input_path: inputPath,
                    portal_path: inputPath,
                    arterial_path: arterialPath,
                    venous_path: venousPath,
                    selected_series_uid: selectedPortalUid || selectedSeriesUid,
                    portal_series_uid: selectedPortalUid || selectedSeriesUid,
                    arterial_series_uid: arterialPath ? null : (selectedArterialUid || null),
                    venous_series_uid: venousPath ? null : (selectedVenousUid || null),
                    use_fast: useFast,
                    target_organs: targetOrgans,
                    segmentation_task: segmentationTask,
                    reconstruct_vessels: reconstructVessels,
                    extract_ivc: extractIvc,
                    separate_vessels: separateVessels,
                    vascular_engine: vascularEngine,
                    vesselness_filter: vesselnessFilter,
                    vessel_preset: vesselPreset,
                    vessel_min_hu: vesselMinHuVal,
                    vessel_max_hu: vesselMaxHuVal,
                    patient_weight: weight,
                    patient_height: height,
                    patient_sex: sex
                })
            });

            if (!res.ok) {
                const errData = await res.json();
                throw new Error(errData.detail || "Échec du lancement");
            }

            const data = await res.json();
            currentJobId = data.job_id;

            // Démarrage du flux SSE pour les logs
            startLogStream(currentJobId);

        } catch (err) {
            alert(`Erreur : ${err.message}`);
            btnStartAnalysis.disabled = false;
            btnStartAnalysis.innerHTML = `⚡ Démarrer la Volumétrie`;
        }
    });

    // --- Streaming SSE des Logs & Progression ---
    function startLogStream(jobId) {
        if (eventSource) eventSource.close();

        eventSource = new EventSource(`/api/stream/${jobId}`);

        eventSource.onmessage = (event) => {
            const msg = JSON.parse(event.data);

            // Progression
            if (msg.progress !== undefined) {
                progressBarFill.style.width = `${msg.progress}%`;
                progressPercent.textContent = `${msg.progress}%`;
            }
            if (msg.step) {
                progressStep.textContent = msg.step;
            }

            // Nouveaux logs
            if (msg.new_logs && msg.new_logs.length > 0) {
                msg.new_logs.forEach(line => {
                    const p = document.createElement('div');
                    p.className = 'terminal-line';
                    if (line.includes('[PROGRESS')) p.classList.add('progress');
                    else if (line.includes('[INFO]')) p.classList.add('info');
                    else if (line.includes('[ERROR]')) p.classList.add('error');
                    p.textContent = line;
                    terminalLogs.appendChild(p);
                });
                terminalLogs.scrollTop = terminalLogs.scrollHeight;
            }

            // Fin de traitement
            if (msg.status === 'completed') {
                eventSource.close();
                btnStartAnalysis.disabled = false;
                btnStartAnalysis.innerHTML = `⚡ Démarrer la Volumétrie`;
                fetchAndDisplayResults(jobId);
            } else if (msg.status === 'error') {
                eventSource.close();
                // Double vérification au cas où le fichier result.json est déjà écrit sur le disque
                fetch(`/api/job/${jobId}`)
                    .then(res => res.json())
                    .then(jobData => {
                        btnStartAnalysis.disabled = false;
                        btnStartAnalysis.innerHTML = `⚡ Démarrer la Volumétrie`;
                        if (jobData.status === 'completed') {
                            fetchAndDisplayResults(jobId);
                        } else {
                            progressStep.textContent = `Échec de l'analyse : ${jobData.error || msg.error || 'Erreur interne'}`;
                        }
                    })
                    .catch(() => {
                        btnStartAnalysis.disabled = false;
                        btnStartAnalysis.innerHTML = `⚡ Démarrer la Volumétrie`;
                        progressStep.textContent = `Échec de l'analyse : ${msg.error || 'Erreur interne'}`;
                    });
            }
        };

        eventSource.onerror = () => {
            eventSource.close();
        };
    }

    // Interruption du travail
    btnCancelJob.addEventListener('click', async () => {
        if (!currentJobId) return;
        if (!confirm("Voulez-vous vraiment interrompre l'analyse en cours ?")) return;

        try {
            await fetch(`/api/cancel/${currentJobId}`, { method: 'POST' });
            if (eventSource) eventSource.close();
            btnStartAnalysis.disabled = false;
            btnStartAnalysis.innerHTML = `⚡ Démarrer la Volumétrie`;
            progressStep.textContent = "Analyse interrompue.";
        } catch (e) {
            console.error(e);
        }
    });

    // --- Affichage des Résultats & Visualisation 3D ---
    async function fetchAndDisplayResults(jobId, options = {}) {
        const shouldSwitchTab = options.switchTab !== false;
        currentJobId = jobId;
        try {
            const res = await fetch(`/api/job/${jobId}`);
            const data = await res.json();
            const result = data.result;

            if (!result || result.status !== 'success') {
                if (shouldSwitchTab) {
                    alert("Résultats incomplets ou erreur lors du traitement.");
                }
                return;
            }

            // Basculer vers l'onglet résultats si demandé explicitement
            if (shouldSwitchTab && resultsTabBtn) {
                resultsTabBtn.click();
            }

            // 1. KPI Cards
            const liver = result.liver || {};
            kpiLiverVol.textContent = liver.volume_cm3 ? liver.volume_cm3.toLocaleString('fr-FR') : '--';
            kpiLiverVolLiters.textContent = liver.volume_liters ? `${liver.volume_liters} L` : '';

            // Densité & Stéatose
            if (liver.mean_hu !== null && liver.mean_hu !== undefined) {
                kpiLiverDensity.textContent = `${liver.mean_hu} HU`;
                const steat = result.steatosis_evaluation;
                if (steat) {
                    kpiSteatosisBadge.style.display = 'inline-block';
                    kpiSteatosisBadge.className = `badge ${steat.warning ? 'badge-warning' : 'badge-success'}`;
                    kpiSteatosisBadge.textContent = steat.status;
                }
            } else {
                kpiLiverDensity.textContent = '--';
                kpiSteatosisBadge.style.display = 'none';
            }

            // Volume Théorique (Vauthey), Critères de Lille, Stéatose & Ratio Hépato-Splénique
            try {
                updateBiometricsDisplay(result.theoretical_volume, result.lille_criteria || (liver && liver.lille_criteria), liver, result.patient_info || {}, result.steatosis_evaluation, result.hepato_splenic_ratio, result.spleen, result);
            } catch (errBio) {
                console.error("Erreur updateBiometricsDisplay :", errBio);
            }

            // Rate (si sélectionnée)
            const spleen = result.spleen;
            if (spleen && spleen.volume_cm3) {
                kpiSpleenCard.style.display = 'block';
                kpiSpleenVol.textContent = `${spleen.volume_cm3.toLocaleString('fr-FR')} cm³`;
                const hs = result.hepato_splenic_ratio;
                kpiHsRatio.textContent = hs ? `Ratio Foie/Rate : ${hs.ratio}` : '';
            } else {
                kpiSpleenCard.style.display = 'none';
            }

            // 2. Volumétrie des Segments de Couinaud (si disponible)
            const couinaudSec = document.getElementById('couinaudSection');
            const couinaudTbody = document.getElementById('couinaudTableBody');
            const couinaudSegments = result.couinaud_segments || (liver && liver.couinaud_segments);

            if (couinaudSegments && Object.keys(couinaudSegments).length > 0) {
                if (couinaudSec) couinaudSec.style.display = 'block';
                
                // Sous-totaux sectoriels
                if (liver.right_liver_volume_cm3 !== undefined) {
                    const rEl = document.getElementById('rightLiverVol');
                    const rPct = document.getElementById('rightLiverPct');
                    if (rEl) rEl.textContent = liver.right_liver_volume_cm3.toLocaleString('fr-FR');
                    if (rPct) rPct.textContent = `${liver.right_liver_pct}% du foie total`;
                }
                if (liver.left_liver_volume_cm3 !== undefined) {
                    const lEl = document.getElementById('leftLiverVol');
                    const lPct = document.getElementById('leftLiverPct');
                    if (lEl) lEl.textContent = liver.left_liver_volume_cm3.toLocaleString('fr-FR');
                    if (lPct) lPct.textContent = `${liver.left_liver_pct}% du foie total`;
                }
                // Lobe gauche / Secteur latéral (Seg. II + III)
                const latEl = document.getElementById('leftLatLiverVol');
                const latPct = document.getElementById('leftLatLiverPct');
                let latVol = liver.left_lateral_volume_cm3;
                let latP = liver.left_lateral_pct;
                if (latVol === undefined && couinaudSegments) {
                    const s2 = (couinaudSegments.liver_segment_2 && couinaudSegments.liver_segment_2.volume_cm3) || 0;
                    const s3 = (couinaudSegments.liver_segment_3 && couinaudSegments.liver_segment_3.volume_cm3) || 0;
                    latVol = Math.round((s2 + s3) * 100) / 100;
                    latP = liver.volume_cm3 ? Math.round((latVol / liver.volume_cm3) * 1000) / 10 : 0;
                }
                if (latEl && latVol !== undefined) latEl.textContent = latVol.toLocaleString('fr-FR');
                if (latPct && latP !== undefined) latPct.textContent = `${latP}% du foie total`;

                if (liver.caudate_lobe_volume_cm3 !== undefined) {
                    const cEl = document.getElementById('caudateLiverVol');
                    const cPct = document.getElementById('caudateLiverPct');
                    if (cEl) cEl.textContent = liver.caudate_lobe_volume_cm3.toLocaleString('fr-FR');
                    if (cPct) cPct.textContent = `${liver.caudate_lobe_pct}% du foie total`;
                }

                // Remplissage du tableau des 8 segments
                if (couinaudTbody) {
                    couinaudTbody.innerHTML = '';
                    Object.entries(couinaudSegments).forEach(([key, seg]) => {
                        const tr = document.createElement('tr');
                        const colorHex = seg.color_hex || '#38bdf8';
                        const segId = seg.id || key;
                        tr.innerHTML = `
                            <td style="font-weight: 600;">
                                <span class="segment-color-dot" style="background-color: ${colorHex}; box-shadow: 0 0 6px ${colorHex}88;"></span>
                                <span style="color: ${colorHex}; font-weight: 700;">${seg.couinaud_label || seg.name}</span>
                            </td>
                            <td>${seg.anatomical_description || '--'}</td>
                            <td><span style="background:rgba(255,255,255,0.06);padding:0.2rem 0.5rem;border-radius:4px;font-size:0.75rem;">${seg.lobe || 'Foie'}</span></td>
                            <td style="text-align: right; font-weight: 600;">${seg.volume_cm3 ? seg.volume_cm3.toLocaleString('fr-FR') : '--'} cm³</td>
                            <td style="text-align: right; color: var(--accent-liver); font-weight: 600;">${seg.pct_of_liver !== undefined ? `${seg.pct_of_liver}%` : '--'}</td>
                            <td style="text-align: right; color: var(--text-dim);">${seg.mean_hu !== null && seg.mean_hu !== undefined ? `${seg.mean_hu} HU` : '--'}</td>
                            <td style="text-align: center;">
                                <button type="button" class="btn btn-sm btn-seg-3d-toggle active" data-seg-id="${segId}" title="Afficher ou masquer ce segment en 3D">
                                    <span class="seg-toggle-icon">👁️</span> <span class="seg-toggle-label">Visible</span>
                                </button>
                            </td>
                        `;
                        couinaudTbody.appendChild(tr);
                    });

                    // Délégation d'événement pour basculer les segments depuis le tableau
                    couinaudTbody.onclick = (e) => {
                        const btn = e.target.closest('.btn-seg-3d-toggle');
                        if (!btn) return;
                        const segId = btn.getAttribute('data-seg-id');
                        if (!segId || !stlViewerInstance) return;
                        const isVisible = stlViewerInstance.toggleMeshVisibility(segId);
                        updateSegmentUIState(segId, isVisible);
                    };
                }
            } else {
                if (couinaudSec) couinaudSec.style.display = 'none';
            }

            currentResultData = result;

            // 3. Initialisation et chargement du visualiseur 3D STL (Onglet 2)
            try {
                init3DViewer(jobId, result.model_3d);
            } catch (err3d) {
                console.error("Erreur init3DViewer :", err3d);
            }

            // 3b. Initialisation du studio Vaisseaux & Veines 3D (Onglet 4)
            try {
                initVessels3DTab(jobId, result);
            } catch (errVess) {
                console.error("Erreur initVessels3DTab :", errVess);
            }

            // 3c. Initialisation de la simulation d'Hépatectomie 3D (Onglet 6)
            try {
                initHepatectomyTab(jobId, result);
            } catch (errHep) {
                console.error("Erreur initHepatectomyTab :", errHep);
            }

            // 4. Coupes Axiales scanner 2D
            try {
                renderSliceGallery(jobId, result.slice_previews);
            } catch (errSlices) {
                console.error("Erreur renderSliceGallery :", errSlices);
            }

            // 5. Tableaux Patient & Acquisition
            try {
                renderMetadataTables(result);
            } catch (errMeta) {
                console.error("Erreur renderMetadataTables :", errMeta);
            }

            // 6. Liens de téléchargement et Reconstructions MPR
            btnDownloadStl.href = `/api/files/${jobId}/liver.stl`;
            btnDownloadJson.href = `/api/files/${jobId}/result.json`;
            btnOpenReport.href = `/api/report/${jobId}`;
            btnOpenReport.onclick = (e) => {
                e.preventDefault();
                openPdfPreviewModal(jobId, result);
            };

            const btnGoToVessels = document.getElementById('btnGoToVessels');
            if (btnGoToVessels) {
                btnGoToVessels.onclick = () => {
                    const vTabBtn = document.querySelector('[data-tab="vessels-3d"]');
                    if (vTabBtn) vTabBtn.click();
                };
            }

            if (btnOpenMprNewWindow) {
                btnOpenMprNewWindow.href = `/mpr-viewer/${jobId}`;
            }
            if (btnGoToMpr) {
                btnGoToMpr.onclick = () => {
                    const mprTabBtn = document.querySelector('[data-tab="mpr"]');
                    if (mprTabBtn) mprTabBtn.click();
                };
            }
            if (btnMprOpenStandalone) {
                btnMprOpenStandalone.onclick = () => {
                    window.open(`/mpr-viewer/${jobId}`, '_blank');
                };
            }
            const mprIframe = document.getElementById('mprIframe');
            if (mprIframe) {
                mprIframe.src = `/mpr-viewer/${jobId}`;
            }

            // Note : le basculement vers l'onglet résultats est déjà géré en début de fonction selon `shouldSwitchTab`
            // afin de rester sur l'Onglet 1 (Sélection DICOM) au démarrage et jusqu'au clic sur « Démarrer la Volumétrie ».

        } catch (err) {
            console.error("Erreur affichage résultats :", err);
        }
    }

    // Mise à jour de l'affichage du Volume Théorique (Vauthey), des Critères de Lille, de la Stéatose et du Ratio Foie/Rate
    function updateBiometricsDisplay(theo, lille, liver, patientInfo = {}, steat = null, hs = null, spleen = null, fullResult = null) {
        // 1. KPI Vauthey
        if (theo && theo.tlv_vauthey_cm3) {
            kpiTheoVol.textContent = `${theo.tlv_vauthey_cm3.toLocaleString('fr-FR')} cm³`;
            kpiTheoRatio.textContent = `Ratio mesuré / attendu : ${theo.ratio_measured_to_theoretical_pct}%`;
        } else {
            kpiTheoVol.textContent = '--';
            kpiTheoRatio.textContent = 'Poids/Taille non renseignés';
        }

        // 2. Section Bilan de Lille & Ratios pondéraux
        if (lilleSection) {
            lilleSection.style.display = 'block';

            const patientWeight = (lille && lille.patient_weight_kg) || patientInfo.patient_weight || null;
            if (lillePatientWeightDisp) {
                lillePatientWeightDisp.textContent = patientWeight ? patientWeight : '--';
            }

            // Pré-remplir les champs du simulateur
            if (quickWeight && patientWeight) {
                quickWeight.value = patientWeight;
            }
            const patientHeight = (theo && theo.patient_height_cm) || patientInfo.patient_height || null;
            if (quickHeight && patientHeight) {
                quickHeight.value = patientHeight;
            }

            if (lille) {
                if (lilleTotalBwPct) lilleTotalBwPct.textContent = (lille.total_liver_bw_pct !== undefined && lille.total_liver_bw_pct !== null) ? lille.total_liver_bw_pct : '--';
                if (lilleRightBwPct) lilleRightBwPct.textContent = (lille.right_liver_bw_pct !== undefined && lille.right_liver_bw_pct !== null) ? lille.right_liver_bw_pct : '--';
                if (lilleLeftBwPct) lilleLeftBwPct.textContent = (lille.left_liver_bw_pct !== undefined && lille.left_liver_bw_pct !== null) ? lille.left_liver_bw_pct : '--';
                if (lilleLeftLatBwPct) lilleLeftLatBwPct.textContent = (lille.left_lateral_lobe_bw_pct !== undefined && lille.left_lateral_lobe_bw_pct !== null) ? lille.left_lateral_lobe_bw_pct : '--';

                // Badges de sécurité (seuil 0.5% sur foie non-cirrhotique)
                if (badgeRightSafety) {
                    if (lille.right_liver_safe === true) {
                        badgeRightSafety.className = 'badge badge-success';
                        badgeRightSafety.textContent = '≥ 0.5% Sécurisé';
                    } else if (lille.right_liver_safe === false) {
                        badgeRightSafety.className = 'badge badge-warning';
                        badgeRightSafety.textContent = '< 0.5% Risque PHLF';
                    } else {
                        badgeRightSafety.className = 'badge';
                        badgeRightSafety.textContent = '--';
                    }
                }

                if (badgeLeftSafety) {
                    if (lille.left_liver_safe === true) {
                        badgeLeftSafety.className = 'badge badge-success';
                        badgeLeftSafety.textContent = '≥ 0.5% Sécurisé';
                    } else if (lille.left_liver_safe === false) {
                        badgeLeftSafety.className = 'badge badge-warning';
                        badgeLeftSafety.textContent = '< 0.5% Risque PHLF';
                    } else {
                        badgeLeftSafety.className = 'badge';
                        badgeLeftSafety.textContent = '--';
                    }
                }

                if (badgeLeftLatSafety) {
                    if (lille.left_lateral_safe === true) {
                        badgeLeftLatSafety.className = 'badge badge-success';
                        badgeLeftLatSafety.textContent = '≥ 0.5% Sécurisé';
                    } else if (lille.left_lateral_safe === false) {
                        badgeLeftLatSafety.className = 'badge badge-warning';
                        badgeLeftLatSafety.textContent = '< 0.5% Risque PHLF';
                    } else {
                        badgeLeftLatSafety.className = 'badge';
                        badgeLeftLatSafety.textContent = '--';
                    }
                }

                // Sous-titres % du poids dans les 4 cartes sectorielles Couinaud
                const rBw = document.getElementById('rightLiverBwSub');
                if (rBw) rBw.textContent = (lille.right_liver_bw_pct !== undefined && lille.right_liver_bw_pct !== null) ? `${lille.right_liver_bw_pct}% du poids` : '-- % du poids';

                const lBw = document.getElementById('leftLiverBwSub');
                if (lBw) lBw.textContent = (lille.left_liver_bw_pct !== undefined && lille.left_liver_bw_pct !== null) ? `${lille.left_liver_bw_pct}% du poids` : '-- % du poids';

                const lLatBw = document.getElementById('leftLatLiverBwSub');
                if (lLatBw) lLatBw.textContent = (lille.left_lateral_lobe_bw_pct !== undefined && lille.left_lateral_lobe_bw_pct !== null) ? `${lille.left_lateral_lobe_bw_pct}% du poids` : '-- % du poids';

                const cBw = document.getElementById('caudateLiverBwSub');
                if (cBw) cBw.textContent = (lille.caudate_lobe_bw_pct !== undefined && lille.caudate_lobe_bw_pct !== null) ? `${lille.caudate_lobe_bw_pct}% du poids` : '-- % du poids';
            } else {
                if (lilleTotalBwPct) lilleTotalBwPct.textContent = '--';
                if (lilleRightBwPct) lilleRightBwPct.textContent = '--';
                if (lilleLeftBwPct) lilleLeftBwPct.textContent = '--';
                if (lilleLeftLatBwPct) lilleLeftLatBwPct.textContent = '--';
                if (badgeRightSafety) badgeRightSafety.textContent = 'Poids requis';
                if (badgeLeftSafety) badgeLeftSafety.textContent = 'Poids requis';
                if (badgeLeftLatSafety) badgeLeftLatSafety.textContent = 'Poids requis';
                
                ['rightLiverBwSub', 'leftLiverBwSub', 'leftLatLiverBwSub', 'caudateLiverBwSub'].forEach(id => {
                    const el = document.getElementById(id);
                    if (el) el.textContent = '-- % du poids';
                });
            }
        }

        // 3. Section Stéatose & Atténuation parenchymateuse
        if (steat) {
            if (steatStatus) steatStatus.textContent = steat.status || 'Densité normale';
            if (steatGradeBadge) {
                steatGradeBadge.textContent = steat.grade || 'Grade 0 (Absence)';
                steatGradeBadge.className = `badge ${steat.warning ? 'badge-warning' : 'badge-success'}`;
                if (steat.color) steatGradeBadge.style.backgroundColor = steat.color;
            }
            if (steatLiverHu) steatLiverHu.textContent = steat.mean_hu !== undefined ? `${steat.mean_hu} HU` : '-- HU';
            if (steatInfiltration) steatInfiltration.textContent = steat.infiltration_est || '< 5%';
            if (steatSpleenHu) steatSpleenHu.textContent = (steat.spleen_mean_hu !== undefined && steat.spleen_mean_hu !== null) ? `${steat.spleen_mean_hu} HU` : 'Non mesurée';
            if (steatDiffHu) {
                if (steat.liver_spleen_diff_hu !== undefined && steat.liver_spleen_diff_hu !== null) {
                    const sign = steat.liver_spleen_diff_hu > 0 ? '+' : '';
                    steatDiffHu.textContent = `${sign}${steat.liver_spleen_diff_hu} HU`;
                    steatDiffHu.style.color = steat.liver_spleen_diff_hu < -10 ? '#ef4444' : (steat.liver_spleen_diff_hu < 0 ? '#f59e0b' : '#34d399');
                } else {
                    steatDiffHu.textContent = '--';
                    steatDiffHu.style.color = 'inherit';
                }
            }
            if (steatNoteText) {
                let note = steat.note || '';
                if (steat.differential_interpretation) {
                    note += ` • ${steat.differential_interpretation}`;
                }
                steatNoteText.textContent = note;
            }
        } else if (liver && liver.mean_hu !== null && liver.mean_hu !== undefined) {
            if (steatLiverHu) steatLiverHu.textContent = `${liver.mean_hu} HU`;
        }

        // 4. Section Balance Volumétrique Hépato-Splénique (Ratio Foie / Rate)
        const spleenVol = (hs && hs.spleen_volume_cm3) || (spleen && spleen.volume_cm3) || null;
        if (hs) {
            if (hsRatioVal) hsRatioVal.textContent = hs.ratio;
            if (hsRatioBadge) {
                hsRatioBadge.textContent = hs.status || 'Normal';
                hsRatioBadge.className = `badge ${hs.warning ? 'badge-warning' : 'badge-success'}`;
            }
            if (hsLiverVolDisp) hsLiverVolDisp.textContent = `${(hs.liver_volume_cm3 || liver.volume_cm3 || 0).toLocaleString('fr-FR')} cm³`;
            if (hsSpleenVolDisp) hsSpleenVolDisp.textContent = `${(hs.spleen_volume_cm3 || spleenVol || 0).toLocaleString('fr-FR')} cm³`;
            if (hsInterpretationText) hsInterpretationText.textContent = hs.interpretation || '--';
            if (quickSpleenVol && hs.spleen_volume_cm3) quickSpleenVol.value = hs.spleen_volume_cm3;

            if (kpiSpleenCard) {
                kpiSpleenCard.style.display = 'block';
                if (kpiSpleenVol) kpiSpleenVol.textContent = `${hs.spleen_volume_cm3.toLocaleString('fr-FR')} cm³`;
                if (kpiHsRatio) kpiHsRatio.textContent = `Ratio Foie/Rate : ${hs.ratio} (${hs.status})`;
            }
        } else if (spleenVol) {
            const lVol = liver.volume_cm3 || 0;
            const rat = lVol > 0 ? (lVol / spleenVol).toFixed(2) : '--';
            if (hsRatioVal) hsRatioVal.textContent = rat;
            if (hsLiverVolDisp) hsLiverVolDisp.textContent = `${lVol.toLocaleString('fr-FR')} cm³`;
            if (hsSpleenVolDisp) hsSpleenVolDisp.textContent = `${spleenVol.toLocaleString('fr-FR')} cm³`;
            if (quickSpleenVol) quickSpleenVol.value = spleenVol;
            if (kpiSpleenCard) {
                kpiSpleenCard.style.display = 'block';
                if (kpiSpleenVol) kpiSpleenVol.textContent = `${spleenVol.toLocaleString('fr-FR')} cm³`;
                if (kpiHsRatio) kpiHsRatio.textContent = `Ratio Foie/Rate : ${rat}`;
            }
        } else {
            if (hsRatioVal) hsRatioVal.textContent = '--';
            if (hsRatioBadge) {
                hsRatioBadge.textContent = 'Non mesurée';
                hsRatioBadge.className = 'badge';
            }
            if (hsLiverVolDisp) hsLiverVolDisp.textContent = liver.volume_cm3 ? `${liver.volume_cm3.toLocaleString('fr-FR')} cm³` : '--';
            if (hsSpleenVolDisp) hsSpleenVolDisp.textContent = 'Non mesuré';
            if (hsInterpretationText) hsInterpretationText.textContent = "Rate non segmentée. Indiquez le volume de la rate ci-dessus pour calculer le ratio hépato-splénique.";
        }

        // 5. Section Charge Tumorale & Lésions Focales (Nath & Saha, 2026 / 3D-IRCADb-01)
        const tum = (fullResult && fullResult.tumour_analysis) || (liver && liver.tumour_analysis) || null;
        const tumourCard = document.getElementById('tumourCardContainer');
        const tumourBurdenVal = document.getElementById('tumourBurdenVal');
        const tumourVolDisp = document.getElementById('tumourVolDisp');
        const functionalLiverVolDisp = document.getElementById('functionalLiverVolDisp');
        const tumourStatusBadge = document.getElementById('tumourStatusBadge');
        const tumourNoteText = document.getElementById('tumourNoteText');

        if (tum && tum.detected) {
            if (tumourCard) tumourCard.style.display = 'flex';
            if (tumourBurdenVal) tumourBurdenVal.textContent = `${tum.tumour_burden_pct}%`;
            if (tumourVolDisp) tumourVolDisp.textContent = `${(tum.total_tumour_volume_cm3 || 0).toLocaleString('fr-FR')} cm³`;
            if (functionalLiverVolDisp) functionalLiverVolDisp.textContent = `${(tum.functional_liver_volume_cm3 || 0).toLocaleString('fr-FR')} cm³`;
            if (tumourStatusBadge) {
                tumourStatusBadge.textContent = tum.location ? `${tum.location}` : 'Confinement 3D';
                tumourStatusBadge.className = 'badge badge-warning';
            }
            if (tumourNoteText) {
                tumourNoteText.textContent = `Charge tumorale de ${tum.tumour_burden_pct}%. Le parenchyme fonctionnel sain net (${tum.functional_liver_volume_cm3} cm³) est déduit pour sécuriser les critères de Lille.`;
            }

            // 5.b Marges Chirurgicales 3D (rmsandu / segmentation-eval 2026)
            const marginsBlock = document.getElementById('surgicalMarginsBlock');
            const sm = (fullResult && fullResult.surgical_margins) || null;
            if (sm && sm.calculated && sm.margins) {
                if (marginsBlock) marginsBlock.style.display = 'block';
                const r0Badge = document.getElementById('surgicalR0Badge');
                if (r0Badge) {
                    r0Badge.textContent = sm.r0_status || 'R0';
                    r0Badge.className = `badge ${sm.r0_badge || 'badge-info'}`;
                }
                const mPV = document.getElementById('marginPVVal');
                const mHV = document.getElementById('marginHVVal');
                const mArt = document.getElementById('marginArtVal');
                const mIVC = document.getElementById('marginIVCVal');
                const mCap = document.getElementById('marginCapsuleVal');

                if (mPV && sm.margins.portal_vein) mPV.textContent = `${sm.margins.portal_vein.distance_mm} mm`;
                if (mHV && sm.margins.hepatic_vein) mHV.textContent = `${sm.margins.hepatic_vein.distance_mm} mm`;
                if (mArt && sm.margins.hepatic_artery) mArt.textContent = `${sm.margins.hepatic_artery.distance_mm} mm`;
                if (mIVC && sm.margins.inferior_vena_cava) mIVC.textContent = `${sm.margins.inferior_vena_cava.distance_mm} mm`;
                if (mCap && sm.margins.liver_capsule) mCap.textContent = `${sm.margins.liver_capsule.distance_mm} mm`;
            } else if (marginsBlock) {
                marginsBlock.style.display = 'none';
            }
        } else if (tumourCard) {
            const marginsBlock = document.getElementById('surgicalMarginsBlock');
            if (marginsBlock) marginsBlock.style.display = 'none';
            if (tumourBurdenVal) tumourBurdenVal.textContent = '0.00 %';
            if (tumourVolDisp) tumourVolDisp.textContent = '0.0 cm³';
            if (functionalLiverVolDisp) functionalLiverVolDisp.textContent = liver.volume_cm3 ? `${liver.volume_cm3.toLocaleString('fr-FR')} cm³` : '--';
            if (tumourStatusBadge) {
                tumourStatusBadge.textContent = 'Parenchyme Sain';
                tumourStatusBadge.className = 'badge badge-success';
            }
            if (tumourNoteText) {
                tumourNoteText.textContent = 'Aucune lésion focale significative détectée. Parenchyme homogène.';
            }
        }
    }

    // Gestion du clic sur "Actualiser Ratios" (simulateur biométrique & volumétrique)
    if (btnUpdateBiometrics) {
        btnUpdateBiometrics.addEventListener('click', async () => {
            if (!currentJobId) {
                alert("Veuillez d'abord ouvrir ou exécuter une analyse.");
                return;
            }

            const w = parseFloat(quickWeight?.value);
            const h = parseFloat(quickHeight?.value) || null;
            const spleenVol = parseFloat(quickSpleenVol?.value) || null;
            const sex = document.getElementById('patientSex')?.value || "M";

            if (!w && !spleenVol) {
                alert("Veuillez saisir au moins le poids en kg (ex: 70) ou le volume de rate en cm³ (ex: 220).");
                return;
            }

            btnUpdateBiometrics.disabled = true;
            const originalHtml = btnUpdateBiometrics.innerHTML;
            btnUpdateBiometrics.innerHTML = `⏳ Calcul...`;

            try {
                const res = await fetch(`/api/job/${currentJobId}/biometrics`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        patient_weight: w || null,
                        patient_height: h || null,
                        patient_sex: sex,
                        spleen_volume_cm3: spleenVol || null
                    })
                });

                if (!res.ok) {
                    const errData = await res.json();
                    throw new Error(errData.detail || "Erreur de mise à jour");
                }

                const data = await res.json();
                if (data.success) {
                    updateBiometricsDisplay(
                        data.theoretical_volume,
                        data.lille_criteria,
                        data.liver,
                        {
                            patient_weight: w,
                            patient_height: h,
                            patient_sex: sex
                        },
                        data.steatosis_evaluation,
                        data.hepato_splenic_ratio,
                        data.spleen,
                        data
                    );
                    btnUpdateBiometrics.innerHTML = `✓ Ratios actualisés !`;
                    setTimeout(() => {
                        btnUpdateBiometrics.innerHTML = originalHtml;
                        btnUpdateBiometrics.disabled = false;
                    }, 1800);
                }
            } catch (err) {
                alert(`Erreur : ${err.message}`);
                btnUpdateBiometrics.innerHTML = originalHtml;
                btnUpdateBiometrics.disabled = false;
            }
        });
    }

    // Synchronisation de l'état de visibilité d'un segment entre les pastilles 3D et le tableau de données
    function updateSegmentUIState(segId, isVisible) {
        // 1. Pastille dans la barre de contrôle 3D
        const pill = document.querySelector(`.segment-pill[data-seg-id="${segId}"]`);
        if (pill) {
            pill.classList.toggle('active', isVisible);
            pill.classList.toggle('inactive', !isVisible);
            const eye = pill.querySelector('.segment-pill-eye');
            if (eye) eye.textContent = isVisible ? '👁️' : '🚫';
        }
        // 2. Bouton dans le tableau Couinaud
        const tblBtn = document.querySelector(`.btn-seg-3d-toggle[data-seg-id="${segId}"]`);
        if (tblBtn) {
            tblBtn.classList.toggle('active', isVisible);
            tblBtn.classList.toggle('inactive', !isVisible);
            const icon = tblBtn.querySelector('.seg-toggle-icon');
            const label = tblBtn.querySelector('.seg-toggle-label');
            if (icon) icon.textContent = isVisible ? '👁️' : '🚫';
            if (label) label.textContent = isVisible ? 'Visible' : 'Masqué';
        }
        // 3. Mise à jour du compteur global
        updateVisibleSegmentsCount();
    }

    function updateVisibleSegmentsCount() {
        const countEl = document.getElementById('segmentsVisibleCount');
        if (!countEl || !stlViewerInstance || !stlViewerInstance.meshes || stlViewerInstance.meshes.length === 0) return;
        const total = stlViewerInstance.meshes.length;
        const visible = stlViewerInstance.meshes.filter(m => m.visible).length;
        countEl.textContent = `${visible}/${total} visibles`;
        if (visible === 0) {
            countEl.style.color = '#ef4444';
            countEl.style.borderColor = 'rgba(239, 68, 68, 0.4)';
            countEl.style.background = 'rgba(239, 68, 68, 0.15)';
        } else if (visible === total) {
            countEl.style.color = '#38bdf8';
            countEl.style.borderColor = 'rgba(56, 189, 248, 0.3)';
            countEl.style.background = 'rgba(56, 189, 248, 0.15)';
        } else {
            countEl.style.color = '#fbbf24';
            countEl.style.borderColor = 'rgba(251, 191, 36, 0.4)';
            countEl.style.background = 'rgba(251, 191, 36, 0.15)';
        }
    }

    // Initialisation du visualiseur 3D (Gestion Multi-Segments ou Modèle Unifié)
    async function init3DViewer(jobId, modelInfo) {
        if (!modelInfo || !modelInfo.available) {
            document.getElementById('viewer3dContainer').innerHTML = `
                <div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--text-dim);">
                    Modèle 3D non disponible.
                </div>`;
            return;
        }

        if (!stlViewerInstance) {
            stlViewerInstance = new MedicalSTLViewer('stlCanvas');
            setupViewerToolbar();
        }

        const modelInfoText = document.getElementById('modelInfoText');
        const legendContainer = document.getElementById('segments3DLegend');
        const pillsContainer = document.getElementById('segmentsPillsContainer');
        const vesselsLegend = document.getElementById('vessels3DLegend');
        const vesselsPills = document.getElementById('vesselsPillsContainer');
        const btnToggleParenchyma = document.getElementById('btnToggleParenchymaOpacity');

        const hasSegments = (modelInfo.has_segments && modelInfo.segments && modelInfo.segments.length > 0);
        const hasVessels = (modelInfo.has_vessels && modelInfo.vessels && modelInfo.vessels.length > 0);

        // Cas A : Multi-segments Couinaud ou Vaisseaux 3D disponibles
        if (hasSegments || hasVessels) {
            const countInfo = [];
            if (hasSegments) countInfo.push(`${modelInfo.segments.length} segments`);
            if (hasVessels) countInfo.push(`${modelInfo.vessels.length} structures vasculaires`);
            if (modelInfoText) modelInfoText.textContent = `Chargement 3D (${countInfo.join(', ')})...`;
            
            const segmentsToLoad = [];

            if (hasSegments) {
                modelInfo.segments.forEach(seg => {
                    segmentsToLoad.push({
                        id: seg.id,
                        name: seg.name,
                        number: seg.number,
                        subname: seg.subname,
                        lobe: seg.lobe,
                        color_hex: seg.color_hex,
                        color_rgb: seg.color_rgb,
                        volume_cm3: seg.volume_cm3,
                        pct_of_liver: seg.pct_of_liver,
                        is_vessel: false,
                        url: `/api/files/${jobId}/${seg.filename}`
                    });
                });
            }

            if (hasVessels) {
                modelInfo.vessels.forEach(v => {
                    segmentsToLoad.push({
                        id: v.id,
                        name: v.name,
                        subname: v.subname || '',
                        color_hex: v.color_hex || '#38bdf8',
                        color_rgb: v.color_rgb || [56, 189, 248],
                        is_vessel: true,
                        is_subbranch: !!v.is_subbranch,
                        visible: v.visible !== false,
                        url: `/api/files/${jobId}/${v.filename}`
                    });
                });
            }

            try {
                await stlViewerInstance.loadSegments(segmentsToLoad);

                if (modelInfoText) {
                    modelInfoText.textContent = `${countInfo.join(' • ')} • ${stlViewerInstance.trianglesCount.toLocaleString('fr-FR')} polygones`;
                }

                // Si des vaisseaux sont présents, activer par défaut la semi-transparence du parenchyme hépatique
                const sliderOp = document.getElementById('sliderParenchymaOpacity');
                const lblOp = document.getElementById('lblParenchymaOpacity');
                if (hasVessels) {
                    stlViewerInstance.setParenchymaOpacity(0.32);
                    if (sliderOp) sliderOp.value = 32;
                    if (lblOp) lblOp.textContent = '32%';
                    if (btnToggleParenchyma) {
                        btnToggleParenchyma.textContent = '🪟 Translucide';
                        btnToggleParenchyma.style.borderColor = '#38bdf8';
                        btnToggleParenchyma.style.color = '#38bdf8';
                    }
                } else {
                    stlViewerInstance.setParenchymaOpacity(1.0);
                    if (sliderOp) sliderOp.value = 100;
                    if (lblOp) lblOp.textContent = '100%';
                }

                // 1. Légende et pastilles des segments de Couinaud
                if (hasSegments && legendContainer && pillsContainer) {
                    legendContainer.style.display = 'flex';
                    pillsContainer.innerHTML = '';

                    modelInfo.segments.forEach(seg => {
                        const pill = document.createElement('button');
                        pill.type = 'button';
                        pill.className = 'segment-pill active';
                        pill.setAttribute('data-seg-id', seg.id);
                        pill.style.setProperty('--pill-color', seg.color_hex || '#38bdf8');
                        pill.title = `${seg.name} (${seg.subname}) - Cliquer pour masquer / afficher en 3D`;
                        pill.innerHTML = `
                            <span class="segment-pill-eye">👁️</span>
                            <span class="segment-pill-dot" style="background:${seg.color_hex || '#38bdf8'};box-shadow:0 0 6px ${seg.color_hex || '#38bdf8'};"></span>
                            <span class="segment-pill-name">${seg.number ? 'Seg ' + seg.number : seg.name}</span>
                            <span class="segment-pill-vol">${seg.volume_cm3} cm³</span>
                        `;

                        pill.addEventListener('click', () => {
                            const isVisible = stlViewerInstance.toggleMeshVisibility(seg.id);
                            updateSegmentUIState(seg.id, isVisible);
                        });

                        pillsContainer.appendChild(pill);
                    });

                    // Synchronisation initiale de l'état et du compteur
                    modelInfo.segments.forEach(seg => {
                        updateSegmentUIState(seg.id, true);
                    });
                    updateVisibleSegmentsCount();

                    // Boutons tout afficher / tout masquer segments
                    const btnShowAll = document.getElementById('btnShowAllSegments');
                    const btnHideAll = document.getElementById('btnHideAllSegments');

                    if (btnShowAll) {
                        btnShowAll.onclick = () => {
                            modelInfo.segments.forEach(s => {
                                stlViewerInstance.setMeshVisibility(s.id, true);
                                updateSegmentUIState(s.id, true);
                            });
                        };
                    }

                    if (btnHideAll) {
                        btnHideAll.onclick = () => {
                            modelInfo.segments.forEach(s => {
                                stlViewerInstance.setMeshVisibility(s.id, false);
                                updateSegmentUIState(s.id, false);
                            });
                        };
                    }

                    // Boutons de filtres anatomiques sectoriels
                    document.querySelectorAll('.btn-segment-preset').forEach(btn => {
                        btn.onclick = () => {
                            const preset = btn.getAttribute('data-preset');
                            let targetIds = [];
                            if (preset === 'right') {
                                targetIds = ['liver_segment_5', 'liver_segment_6', 'liver_segment_7', 'liver_segment_8'];
                            } else if (preset === 'left') {
                                targetIds = ['liver_segment_2', 'liver_segment_3', 'liver_segment_4'];
                            } else if (preset === 'left_lateral') {
                                targetIds = ['liver_segment_2', 'liver_segment_3'];
                            } else if (preset === 'caudate') {
                                targetIds = ['liver_segment_1'];
                            }

                            if (stlViewerInstance && stlViewerInstance.meshes) {
                                modelInfo.segments.forEach(s => {
                                    const shouldShow = targetIds.includes(s.id);
                                    stlViewerInstance.setMeshVisibility(s.id, shouldShow);
                                    updateSegmentUIState(s.id, shouldShow);
                                });
                            }
                        };
                    });
                } else if (legendContainer) {
                    legendContainer.style.display = 'none';
                }

                // 2. Légende et pastilles des vaisseaux hépatiques 3D
                if (hasVessels && vesselsLegend && vesselsPills) {
                    vesselsLegend.style.display = 'flex';
                    vesselsPills.innerHTML = '';

                    modelInfo.vessels.forEach(v => {
                        const isInitVis = v.visible !== false;
                        const vPill = document.createElement('button');
                        vPill.type = 'button';
                        vPill.className = `segment-pill ${isInitVis ? 'active' : 'hidden-seg'}`;
                        vPill.setAttribute('data-vessel-id', v.id);
                        vPill.style.setProperty('--pill-color', v.color_hex || '#38bdf8');
                        vPill.title = `${v.name} (${v.subname}) - Cliquer pour masquer / afficher en 3D`;
                        vPill.innerHTML = `
                            <span class="segment-pill-eye">${isInitVis ? '👁️' : '🚫'}</span>
                            <span class="segment-pill-dot" style="background:${v.color_hex || '#38bdf8'};box-shadow:0 0 6px ${v.color_hex || '#38bdf8'};"></span>
                            <span class="segment-pill-name" style="font-weight:700;">${v.name}</span>
                        `;

                        vPill.onclick = () => {
                            const isVisible = stlViewerInstance.toggleMeshVisibility(v.id);
                            vPill.classList.toggle('active', isVisible);
                            vPill.classList.toggle('hidden-seg', !isVisible);
                            const eye = vPill.querySelector('.segment-pill-eye');
                            if (eye) eye.textContent = isVisible ? '👁️' : '🚫';
                        };

                        vesselsPills.appendChild(vPill);
                    });

                    const btnShowAllVessels = document.getElementById('btnShowAllVessels');
                    const btnHideAllVessels = document.getElementById('btnHideAllVessels');

                    if (btnShowAllVessels) {
                        btnShowAllVessels.onclick = () => {
                            modelInfo.vessels.forEach(v => {
                                stlViewerInstance.setMeshVisibility(v.id, true);
                                const p = vesselsPills.querySelector(`[data-vessel-id="${v.id}"]`);
                                if (p) {
                                    p.classList.add('active');
                                    p.classList.remove('hidden-seg');
                                    const eye = p.querySelector('.segment-pill-eye');
                                    if (eye) eye.textContent = '👁️';
                                }
                            });
                        };
                    }

                    if (btnHideAllVessels) {
                        btnHideAllVessels.onclick = () => {
                            modelInfo.vessels.forEach(v => {
                                stlViewerInstance.setMeshVisibility(v.id, false);
                                const p = vesselsPills.querySelector(`[data-vessel-id="${v.id}"]`);
                                if (p) {
                                    p.classList.remove('active');
                                    p.classList.add('hidden-seg');
                                    const eye = p.querySelector('.segment-pill-eye');
                                    if (eye) eye.textContent = '🚫';
                                }
                            });
                        };
                    }
                } else if (vesselsLegend) {
                    vesselsLegend.style.display = 'none';
                }

            } catch (err) {
                console.warn("Échec du chargement 3D multi-structures, repli sur liver.stl unifié:", err);
                loadFallbackUnifiedSTL(jobId);
            }
        } else {
            // Cas B : Foie unifié (pas de segmentation Couinaud)
            if (legendContainer) legendContainer.style.display = 'none';
            if (vesselsLegend) vesselsLegend.style.display = 'none';
            loadFallbackUnifiedSTL(jobId);
        }
    }

    function loadFallbackUnifiedSTL(jobId) {
        const stlUrl = `/api/files/${jobId}/liver.stl`;
        const modelInfoText = document.getElementById('modelInfoText');
        stlViewerInstance.loadSTLFromUrl(stlUrl)
            .then(() => {
                if (modelInfoText) {
                    modelInfoText.textContent = `Maillage 3D : ${stlViewerInstance.trianglesCount.toLocaleString('fr-FR')} polygones`;
                }
            })
            .catch(err => {
                console.error("Impossible de charger le STL 3D :", err);
            });
    }

    function setupViewerToolbar() {
        document.getElementById('btnResetView')?.addEventListener('click', () => {
            stlViewerInstance?.resetView();
        });
        document.getElementById('btnToggleRotate')?.addEventListener('click', () => {
            stlViewerInstance?.toggleAutoRotate();
        });
        document.getElementById('btnToggleWireframe')?.addEventListener('click', () => {
            stlViewerInstance?.toggleWireframe();
        });
        const syncTab2OpacityUI = (opFloat) => {
            const pct = Math.round(Math.max(0, Math.min(1, opFloat)) * 100);
            const sliderOp = document.getElementById('sliderParenchymaOpacity');
            const lblOp = document.getElementById('lblParenchymaOpacity');
            if (sliderOp) sliderOp.value = pct;
            if (lblOp) lblOp.textContent = `${pct}%`;

            const btn = document.getElementById('btnToggleParenchymaOpacity');
            const isTrans = (opFloat < 0.95 && opFloat > 0.01);
            if (btn) {
                btn.textContent = isTrans ? '🪟 Translucide' : (opFloat <= 0.01 ? '🫀 Vasculaire Pur' : '🧱 Opaque');
                btn.style.borderColor = isTrans ? '#38bdf8' : 'var(--border-color)';
                btn.style.color = isTrans ? '#38bdf8' : '#fff';
            }

            const isoBtn = document.getElementById('btnIsolatedVascularView');
            if (isoBtn) {
                isoBtn.style.background = (opFloat <= 0.005) ? 'rgba(56, 189, 248, 0.28)' : 'rgba(56, 189, 248, 0.08)';
                isoBtn.innerHTML = (opFloat <= 0.005) ? '🫀 Vue Vasculaire Active (100%)' : '🫀 Vue Vasculaire Isolée';
            }

            document.querySelectorAll('.btn-parenchyma-opacity').forEach(b => {
                const bOp = parseFloat(b.getAttribute('data-opacity'));
                b.classList.toggle('active', Math.abs(bOp - opFloat) < 0.03);
            });
        };

        const applyTab2Opacity = (opFloat) => {
            if (!stlViewerInstance) return;
            const clamped = Math.max(0.0, Math.min(1.0, opFloat));
            if (clamped <= 0.005) {
                stlViewerInstance.setParenchymaOpacity(0.0);
                stlViewerInstance.setIsolatedVascularView(true);
            } else {
                stlViewerInstance.setIsolatedVascularView(false);
                stlViewerInstance.setParenchymaOpacity(clamped);
            }
            syncTab2OpacityUI(clamped);
        };

        const sliderParenchyma = document.getElementById('sliderParenchymaOpacity');
        if (sliderParenchyma) {
            sliderParenchyma.addEventListener('input', (e) => {
                const pct = parseFloat(e.target.value);
                applyTab2Opacity(isNaN(pct) ? 0.32 : pct / 100.0);
            });
        }

        document.getElementById('btnToggleParenchymaOpacity')?.addEventListener('click', () => {
            if (!stlViewerInstance) return;
            const cur = (stlViewerInstance.parenchymaOpacity !== undefined) ? stlViewerInstance.parenchymaOpacity : 1.0;
            const nextOp = (cur < 0.95) ? 1.0 : 0.32;
            applyTab2Opacity(nextOp);
        });
        document.getElementById('btnIsolatedVascularView')?.addEventListener('click', () => {
            if (!stlViewerInstance) return;
            const isIso = !stlViewerInstance.isolatedVascularMode;
            applyTab2Opacity(isIso ? 0.0 : 0.32);
        });
        document.querySelectorAll('.btn-parenchyma-opacity').forEach(btn => {
            btn.addEventListener('click', () => {
                const op = parseFloat(btn.getAttribute('data-opacity'));
                applyTab2Opacity(isNaN(op) ? 0.32 : op);
            });
        });
        document.querySelectorAll('.btn-view-preset').forEach(btn => {
            btn.addEventListener('click', () => {
                const view = btn.getAttribute('data-view');
                stlViewerInstance?.setAnatomicalView(view);
            });
        });
        document.querySelectorAll('.btn-color-preset').forEach(btn => {
            btn.addEventListener('click', () => {
                const color = btn.getAttribute('data-color');
                stlViewerInstance?.setPresetColor(color);
            });
        });
        document.getElementById('btnCapture3D')?.addEventListener('click', () => {
            if (!stlViewerInstance) return;
            const dataUrl = stlViewerInstance.captureScreenshot();
            const a = document.createElement('a');
            a.href = dataUrl;
            a.download = `vue_3d_foie_${currentJobId || 'capture'}.png`;
            a.click();
        });

        // Contrôles interactifs du gradient HU & découplage vasculaire
        const btnToggleVesselAdj = document.getElementById('btnToggleVesselAdjuster');
        const vesselAdjPanel = document.getElementById('vesselAdjusterPanel');
        if (btnToggleVesselAdj && vesselAdjPanel) {
            btnToggleVesselAdj.onclick = () => {
                const isHidden = vesselAdjPanel.style.display === 'none' || !vesselAdjPanel.style.display;
                vesselAdjPanel.style.display = isHidden ? 'block' : 'none';
                btnToggleVesselAdj.style.background = isHidden ? 'rgba(56, 189, 248, 0.2)' : '';
            };
        }

        const sliderHu = document.getElementById('sliderVesselHuMin');
        const lblHu = document.getElementById('lblVesselHuMin');
        if (sliderHu && lblHu) {
            sliderHu.oninput = (e) => { lblHu.textContent = `${e.target.value} HU`; };
        }

        const sliderSplit = document.getElementById('sliderVesselSplitRatio');
        const lblSplit = document.getElementById('lblVesselSplitRatio');
        if (sliderSplit && lblSplit) {
            sliderSplit.oninput = (e) => { lblSplit.textContent = `${e.target.value}%`; };
        }

        const btnApplyVessel = document.getElementById('btnApplyVesselAdjustment');
        if (btnApplyVessel) {
            btnApplyVessel.onclick = async () => {
                if (!currentJobId) {
                    alert("Veuillez sélectionner ou charger une analyse d'abord.");
                    return;
                }
                const huMin = sliderHu ? parseFloat(sliderHu.value) : 110;
                const splitPct = sliderSplit ? parseFloat(sliderSplit.value) / 100.0 : 0.58;

                btnApplyVessel.disabled = true;
                btnApplyVessel.innerHTML = '⏳ Recalcul...';

                try {
                    const res = await fetch(`/api/job/${currentJobId}/resegment-vessels`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            vessel_min_hu: huMin,
                            vessel_max_hu: 420,
                            split_ratio: splitPct,
                            extract_ivc: true
                        })
                    });
                    if (!res.ok) throw new Error("Échec du réajustement des vaisseaux");
                    const data = await res.json();
                    
                    // Rechargement dynamique du modèle 3D multi-segments & vaisseaux
                    await load3DModel(currentJobId);
                } catch (err) {
                    console.error("Erreur actualisation vaisseaux :", err);
                    alert("Impossible d'actualiser les vaisseaux : " + err.message);
                } finally {
                    btnApplyVessel.disabled = false;
                    btnApplyVessel.innerHTML = '⚡ Actualiser Vaisseaux 3D';
                }
            };
        }
    }

    // =========================================================================
    // STUDIO 3D VAISSEAUX & VEINES (ONGLET 3)
    // =========================================================================

    async function initVessels3DTab(jobId, result) {
        if (!jobId || !result) return;
        currentJobId = jobId;
        currentResultData = result;

        const modelInfo = result.model_3d || {};
        const vascularAnalysis = modelInfo.vascular_analysis || {};

        // 1. Mettre à jour les liens de téléchargement STL direct
        const dlPv = document.getElementById('tab3DlPv');
        const dlHv = document.getElementById('tab3DlHv');
        const dlIvc = document.getElementById('tab3DlIvc');
        const dlAll = document.getElementById('tab3DlAllVessels');
        const dlLiver = document.getElementById('tab3DlLiver');
        const btnDlAllTop = document.getElementById('tab3BtnDownloadAllVessels');

        if (dlPv) dlPv.href = `/api/files/${jobId}/portal_vein.stl`;
        if (dlHv) dlHv.href = `/api/files/${jobId}/hepatic_vein.stl`;
        if (dlIvc) dlIvc.href = `/api/files/${jobId}/inferior_vena_cava.stl`;
        if (dlAll) dlAll.href = `/api/files/${jobId}/liver_vessels.stl`;
        if (btnDlAllTop) btnDlAllTop.href = `/api/files/${jobId}/liver_vessels.stl`;
        if (dlLiver) dlLiver.href = `/api/files/${jobId}/liver.stl`;

        // 2. Mettre à jour les KPI cards
        const kpiIvc = document.getElementById('kpiIvcStatus');
        const kpiPv = document.getElementById('kpiPvStatus');
        const kpiHv = document.getElementById('kpiHvStatus');
        const kpiMethod = document.getElementById('kpiVesselMethod');

        if (kpiIvc) kpiIvc.textContent = vascularAnalysis.inferior_vena_cava_available !== false ? 'Reconstruit' : 'Non détecté';
        if (kpiPv) kpiPv.textContent = vascularAnalysis.portal_vein_available !== false ? 'Reconstruit' : 'Non détecté';
        if (kpiHv) kpiHv.textContent = vascularAnalysis.hepatic_vein_available !== false ? 'Reconstruit' : 'Non détecté';
        if (kpiMethod && vascularAnalysis.method) {
            kpiMethod.textContent = vascularAnalysis.method.trim();
            const mLower = vascularAnalysis.method.toLowerCase();
            if (mLower.includes('openpvhv') || mLower.includes('hvm')) {
                const btnEngineOpenPVHV = document.getElementById('tab3BtnEngineOpenPVHV');
                if (btnEngineOpenPVHV) btnEngineOpenPVHV.click();
            } else if (mLower.includes('rvessel') || mLower.includes('r-vessel')) {
                const btnEngineRVx = document.getElementById('tab3BtnEngineRVesselX');
                if (btnEngineRVx) btnEngineRVx.click();
            }
        }

        // 3. Mettre à jour les curseurs avec les seuils actifs
        const sliderHuMin = document.getElementById('tab3SliderHuMin');
        const lblHuMin = document.getElementById('tab3LblHuMin');
        const sliderHuMax = document.getElementById('tab3SliderHuMax');
        const lblHuMax = document.getElementById('tab3LblHuMax');
        const sliderSplit = document.getElementById('tab3SliderSplitRatio');
        const lblSplit = document.getElementById('tab3LblSplitRatio');

        if (vascularAnalysis.vessel_min_hu !== undefined && sliderHuMin && lblHuMin) {
            sliderHuMin.value = vascularAnalysis.vessel_min_hu;
            lblHuMin.textContent = `${vascularAnalysis.vessel_min_hu} HU`;
        }
        if (vascularAnalysis.vessel_max_hu !== undefined && sliderHuMax && lblHuMax) {
            sliderHuMax.value = vascularAnalysis.vessel_max_hu;
            lblHuMax.textContent = `${vascularAnalysis.vessel_max_hu} HU`;
        }
        if (vascularAnalysis.split_ratio !== undefined && sliderSplit && lblSplit) {
            const pct = Math.round(vascularAnalysis.split_ratio * 100);
            sliderSplit.value = pct;
            lblSplit.textContent = `${pct}%`;
        }

        // 4. Initialiser l'instance MedicalSTLViewer dédiée pour Tab 3
        if (!vesselsViewerInstance) {
            vesselsViewerInstance = new MedicalSTLViewer('vesselsStlCanvas');
            setupTab3ViewerToolbar();
            setupTab3AdjustmentEvents();
        }

        // 5. Charger les segments 3D dans le visualiseur des vaisseaux
        await loadTab3VesselsMeshes(jobId, modelInfo);

        // 6. Afficher le tableau de bord avancé (Territoires ALive, Morphométrie Couinaud & Marges Lésionnelles)
        renderAdvancedLiverDashboard(result.advanced_liver_analysis);

        // 7. Initialiser la fenêtre interactive de coupe CT R-Vessel-X
        await initRvxSliceViewer(jobId);
    }

    function renderAdvancedLiverDashboard(adv) {
        const drainEl = document.getElementById('aliveDrainageContainer');
        const morphoEl = document.getElementById('couinaudMorphoContainer');
        const lesionEl = document.getElementById('lesionMarginMappingContainer');
        if (!adv) return;

        // 1. Territoires de drainage des 3 VSH & Perfusion Portale (ALive Slicer-Liver + HVM)
        if (drainEl && adv.alive_vascular_territories) {
            const vt = adv.alive_vascular_territories;
            const hvd = vt.hepatic_vein_drainage || {};
            const pvp = vt.portal_vein_perfusion || {};
            const rhv = hvd.rhv || {};
            const mhv = hvd.mhv || {};
            const lhv = hvd.lhv || {};

            drainEl.innerHTML = `
                <div style="display:flex; flex-direction:column; gap:0.65rem;">
                    <div style="background:rgba(14,165,233,0.1); border-left:3px solid #0ea5e9; padding:0.5rem 0.65rem; border-radius:4px;">
                        <div style="display:flex; justify-content:space-between; font-weight:700; color:#38bdf8;">
                            <span>● ${rhv.label || 'VSH Droite (RHV)'}</span>
                            <span>${rhv.volume_ml ?? 0} mL (${rhv.pct_of_liver ?? 0}%)</span>
                        </div>
                        <div style="font-size:0.72rem; color:var(--text-dim); margin-top:0.15rem;">
                            Segments drainés : <strong>${rhv.main_segments || 'VI, VII, V/VIII'}</strong> (incluant terminaisons V–VI)
                        </div>
                    </div>

                    <div style="background:rgba(59,130,246,0.1); border-left:3px solid #3b82f6; padding:0.5rem 0.65rem; border-radius:4px;">
                        <div style="display:flex; justify-content:space-between; font-weight:700; color:#60a5fa;">
                            <span>● ${mhv.label || 'VSH Médiane (MHV)'}</span>
                            <span>${mhv.volume_ml ?? 0} mL (${mhv.pct_of_liver ?? 0}%)</span>
                        </div>
                        <div style="font-size:0.72rem; color:var(--text-dim); margin-top:0.15rem;">
                            Segments drainés : <strong>${mhv.main_segments || 'IVa, IVb, V/VIII'}</strong> •
                            Fraction paramédiane droite (V+VIII) : <strong style="color:#fbbf24;">${mhv.paramedian_right_v5_v8_ml ?? 0} mL</strong>
                        </div>
                    </div>

                    <div style="background:rgba(99,102,241,0.1); border-left:3px solid #6366f1; padding:0.5rem 0.65rem; border-radius:4px;">
                        <div style="display:flex; justify-content:space-between; font-weight:700; color:#818cf8;">
                            <span>● ${lhv.label || 'VSH Gauche (LHV)'}</span>
                            <span>${lhv.volume_ml ?? 0} mL (${lhv.pct_of_liver ?? 0}%)</span>
                        </div>
                        <div style="font-size:0.72rem; color:var(--text-dim); margin-top:0.15rem;">
                            Segments drainés : <strong>${lhv.main_segments || 'II, III'}</strong>
                        </div>
                    </div>

                    <div style="margin-top:0.2rem; padding-top:0.55rem; border-top:1px dashed var(--border-color); display:flex; justify-content:space-between; font-size:0.76rem;">
                        <span style="color:#c084fc; font-weight:600;">🟣 Perfusion Porte Droite (RPV) : <strong>${pvp.rpv_volume_ml ?? 0} mL (${pvp.rpv_pct ?? 0}%)</strong></span>
                        <span style="color:#ec4899; font-weight:600;">🩷 Porte Gauche &amp; Hile (LPV) : <strong>${pvp.lpv_volume_ml ?? 0} mL (${pvp.lpv_pct ?? 0}%)</strong></span>
                    </div>
                </div>
            `;
        }

        // 2. Ratios Morphométriques & Resectogram (CT_Couinaud_Segmenter + ALive)
        if (morphoEl && adv.couinaud_morphometrics) {
            const cm = adv.couinaud_morphometrics;
            const sims = (adv.alive_vascular_territories && adv.alive_vascular_territories.resectogram_simulations) || [];
            const statusColor = cm.cirrhosis_risk_level === 'high' ? '#f87171' : (cm.cirrhosis_risk_level === 'warning' ? '#fbbf24' : '#34d399');

            const simsHtml = sims.map(s => `
                <tr style="border-bottom:1px solid rgba(255,255,255,0.06);">
                    <td style="padding:0.35rem 0.3rem; font-weight:600; color:#e2e8f0;">${s.procedure}</td>
                    <td style="padding:0.35rem 0.3rem; text-align:right; color:#38bdf8; font-weight:700;">${s.anatomical_flr_ml} mL (${s.anatomical_flr_pct}%)</td>
                    <td style="padding:0.35rem 0.3rem; text-align:right; color:${s.congested_volume_ml > 0 ? '#fbbf24' : '#34d399'}; font-weight:700;">
                        ${s.functional_non_congested_flr_ml} mL (${s.functional_flr_pct}%)
                    </td>
                </tr>
            `).join('');

            morphoEl.innerHTML = `
                <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:0.5rem; margin-bottom:0.75rem;">
                    <div style="background:rgba(15,23,42,0.7); padding:0.45rem; border-radius:6px; text-align:center; border:1px solid var(--border-color);">
                        <div style="font-size:0.68rem; color:var(--text-muted);">Ratio Caudé / Droit (Harbin)</div>
                        <div style="font-size:0.95rem; font-weight:800; color:${statusColor};">${cm.caudate_to_right_lobe_ratio}</div>
                    </div>
                    <div style="background:rgba(15,23,42,0.7); padding:0.45rem; border-radius:6px; text-align:center; border:1px solid var(--border-color);">
                        <div style="font-size:0.68rem; color:var(--text-muted);">Ratio Foie G / Foie D</div>
                        <div style="font-size:0.95rem; font-weight:800; color:#38bdf8;">${cm.left_to_right_lobe_ratio}</div>
                    </div>
                    <div style="background:rgba(15,23,42,0.7); padding:0.45rem; border-radius:6px; text-align:center; border:1px solid var(--border-color);">
                        <div style="font-size:0.68rem; color:var(--text-muted);">Secteur Latéral G (II+III)</div>
                        <div style="font-size:0.95rem; font-weight:800; color:#c084fc;">${cm.left_lateral_sector_pct}%</div>
                    </div>
                </div>
                <div style="font-size:0.74rem; color:${statusColor}; margin-bottom:0.65rem; padding:0.35rem 0.5rem; background:rgba(15,23,42,0.5); border-radius:4px;">
                    🩺 <strong>Bilan Morphométrique :</strong> ${cm.cirrhosis_morpho_status}
                </div>
                <div style="font-size:0.73rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; margin-bottom:0.3rem;">
                    Simulateur Resectogram (FLR Brut vs FLR Non Congestif) :
                </div>
                <table style="width:100%; border-collapse:collapse; font-size:0.72rem;">
                    <thead>
                        <tr style="color:var(--text-muted); border-bottom:1px solid var(--border-color);">
                            <th style="text-align:left; padding:0.25rem;">Geste Chirurgical</th>
                            <th style="text-align:right; padding:0.25rem;">FLR Anatomique</th>
                            <th style="text-align:right; padding:0.25rem;">FLR Non Congestif</th>
                        </tr>
                    </thead>
                    <tbody>${simsHtml}</tbody>
                </table>
            `;
        }

        // 3. Cartographie Lésionnelle & Marges Vasculaires par Segment (I à VIII)
        if (lesionEl && adv.lesion_and_margin_mapping) {
            const lm = adv.lesion_and_margin_mapping;
            const prox = lm.segment_vascular_proximity || [];
            const lesions = lm.lesions || [];

            let lesionBanner = `
                <div style="background:rgba(16,185,129,0.1); border:1px solid rgba(16,185,129,0.3); color:#34d399; padding:0.5rem 0.75rem; border-radius:6px; margin-bottom:0.75rem; font-size:0.78rem;">
                    ✅ <strong>Bilan Lésionnel Focal :</strong> ${lm.status_summary}
                </div>
            `;
            if (lesions.length > 0) {
                lesionBanner = lesions.map(l => `
                    <div style="background:rgba(245,158,11,0.12); border:1px solid rgba(245,158,11,0.4); color:#fbbf24; padding:0.6rem 0.8rem; border-radius:6px; margin-bottom:0.75rem; font-size:0.78rem;">
                        ⚠️ <strong>Lésion Focale Détectée (${l.primary_segment}) :</strong> Diamètre RECIST <strong>${l.recist_max_diameter_mm} mm</strong> (${l.volume_ml} mL) •
                        Marge vasculaire minimale : <strong>${l.min_vascular_margin_mm} mm</strong> (${l.r0_resectability_status})
                    </div>
                `).join('');
            }

            const proxCards = prox.map(p => `
                <div style="background:rgba(15,23,42,0.65); border:1px solid var(--border-color); border-radius:6px; padding:0.5rem 0.65rem;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.25rem;">
                        <span style="font-weight:700; color:#fff; font-size:0.8rem;">${p.segment_roman}</span>
                        <span style="font-size:0.74rem; color:#38bdf8; font-weight:700;">${p.volume_cm3} mL</span>
                    </div>
                    <div style="font-size:0.71rem; color:var(--text-dim);">
                        Drainage : <strong style="color:#93c5fd;">${p.dominant_drainage}</strong>
                    </div>
                    <div style="font-size:0.71rem; color:var(--text-dim); margin-top:0.15rem;">
                        Axe majeur proche : <strong style="color:#c084fc;">${p.closest_major_vessel}</strong> (${p.vascular_depth_p10_mm} mm)
                    </div>
                </div>
            `).join('');

            lesionEl.innerHTML = `
                ${lesionBanner}
                <div style="display:grid; grid-template-columns:repeat(auto-fill, minmax(210px, 1fr)); gap:0.6rem;">
                    ${proxCards}
                </div>
            `;
        }
    }

    let lastLoadedTab3JobId = null;

    async function loadTab3VesselsMeshes(jobId, modelInfo, preserveCamera = null) {
        if (typeof refreshRvx3DOverlay === 'function') {
            refreshRvx3DOverlay(jobId, typeof rvxCurrentSliceZ === 'number' ? rvxCurrentSliceZ : 0);
        }
        if (!vesselsViewerInstance) return;
        const shouldPreserve = preserveCamera !== null ? preserveCamera : (lastLoadedTab3JobId === jobId && vesselsViewerInstance.meshes && vesselsViewerInstance.meshes.length > 0);
        const savedCam = shouldPreserve ? {
            distance: vesselsViewerInstance.camera.distance,
            panX: vesselsViewerInstance.camera.panX,
            panY: vesselsViewerInstance.camera.panY,
            rotationX: vesselsViewerInstance.camera.rotationX,
            rotationY: vesselsViewerInstance.camera.rotationY,
            autoRotate: vesselsViewerInstance.autoRotate,
            parenchymaOpacity: vesselsViewerInstance.parenchymaOpacity,
            isolatedVascularMode: vesselsViewerInstance.isolatedVascularMode
        } : null;
        const savedVis = {};
        if (shouldPreserve && vesselsViewerInstance.meshes) {
            vesselsViewerInstance.meshes.forEach(m => {
                savedVis[m.id] = m.visible;
            });
        }
        lastLoadedTab3JobId = jobId;

        const cacheBust = Date.now();
        const infoText = document.getElementById('tab3ModelInfoText');
        if (infoText) infoText.textContent = "Chargement des maillages 3D...";

        const segmentsToLoad = [
            // Repère anatomique : Foie fantôme translucide
            {
                id: 'liver_ghost',
                name: 'Parenchyme Hépatique (Repère)',
                color_hex: '#94a3b8',
                color_rgb: [148, 163, 184],
                is_vessel: false,
                visible: savedVis['liver_ghost'] !== undefined ? savedVis['liver_ghost'] : true,
                url: `/api/files/${jobId}/liver.stl?t=${cacheBust}`
            }
        ];

        // Structures vasculaires
        if (modelInfo && modelInfo.vessels && modelInfo.vessels.length > 0) {
            modelInfo.vessels.forEach(v => {
                const initVis = savedVis[v.id] !== undefined ? savedVis[v.id] : (v.visible !== false);
                segmentsToLoad.push({
                    id: v.id,
                    name: v.name,
                    subname: v.subname || '',
                    color_hex: v.color_hex || '#38bdf8',
                    color_rgb: v.color_rgb || [56, 189, 248],
                    is_vessel: true,
                    is_subbranch: !!v.is_subbranch,
                    visible: initVis,
                    url: `/api/files/${jobId}/${v.filename}?t=${cacheBust}`
                });
            });
        } else {
            // Replis par défaut si structure standard présente
            segmentsToLoad.push(
                {
                    id: 'portal_vein',
                    name: 'Veine Porte',
                    color_hex: '#38bdf8',
                    color_rgb: [56, 189, 248],
                    is_vessel: true,
                    visible: savedVis['portal_vein'] !== undefined ? savedVis['portal_vein'] : true,
                    url: `/api/files/${jobId}/portal_vein.stl?t=${cacheBust}`
                },
                {
                    id: 'hepatic_vein',
                    name: 'Veines Sus-Hépatiques',
                    color_hex: '#2563eb',
                    color_rgb: [37, 99, 235],
                    is_vessel: true,
                    visible: savedVis['hepatic_vein'] !== undefined ? savedVis['hepatic_vein'] : true,
                    url: `/api/files/${jobId}/hepatic_vein.stl?t=${cacheBust}`
                },
                {
                    id: 'inferior_vena_cava',
                    name: 'Veine Cave Inférieure',
                    color_hex: '#1e3a8a',
                    color_rgb: [30, 58, 138],
                    is_vessel: true,
                    visible: savedVis['inferior_vena_cava'] !== undefined ? savedVis['inferior_vena_cava'] : true,
                    url: `/api/files/${jobId}/inferior_vena_cava.stl?t=${cacheBust}`
                }
            );
        }

        try {
            vesselsViewerInstance.resize();
            await vesselsViewerInstance.loadSegments(segmentsToLoad, (loaded, total) => {
                if (infoText) {
                    infoText.textContent = `Chargement 3D (${loaded}/${total})...`;
                }
            });
            if (savedCam) {
                vesselsViewerInstance.camera.distance = savedCam.distance;
                vesselsViewerInstance.camera.panX = savedCam.panX;
                vesselsViewerInstance.camera.panY = savedCam.panY;
                vesselsViewerInstance.camera.rotationX = savedCam.rotationX;
                vesselsViewerInstance.camera.rotationY = savedCam.rotationY;
                vesselsViewerInstance.autoRotate = savedCam.autoRotate;
                vesselsViewerInstance.setIsolatedVascularView(!!savedCam.isolatedVascularMode);
                vesselsViewerInstance.setParenchymaOpacity(savedCam.parenchymaOpacity ?? 0.18);
            } else {
                // Par défaut, activer le mode fantôme pour le parenchyme hépatique (18%)
                vesselsViewerInstance.setParenchymaOpacity(0.18);
            }
            vesselsViewerInstance.resize();
            setTimeout(() => vesselsViewerInstance?.resize(), 120);
            if (infoText) {
                infoText.textContent = `${segmentsToLoad.length} structures • ${vesselsViewerInstance.trianglesCount.toLocaleString('fr-FR')} polygones`;
            }

            // Générer les pilules interactives de visibilité
            renderTab3VesselsPills(segmentsToLoad);
            if (preserveCamera) {
                if (currentResultData && modelInfo && modelInfo.vessels) {
                    if (!currentResultData.model_3d) currentResultData.model_3d = {};
                    currentResultData.model_3d.vessels = modelInfo.vessels;
                }
                hepLoadedJobId = null; // Forcer le rechargement des vaisseaux/tumeurs modifiés dans l'Onglet 6 (Hépatectomie)
            }
        } catch (err) {
            console.error("Erreur chargement maillages vasculaires Tab 3 :", err);
            if (infoText) infoText.textContent = "Erreur de chargement 3D";
        }
    }

    function renderTab3VesselsPills(segmentsList) {
        const pillsContainer = document.getElementById('tab3VesselsPillsContainer');
        if (!pillsContainer) return;
        pillsContainer.innerHTML = '';

        segmentsList.forEach(seg => {
            const isInitVis = seg.visible !== false;
            const pill = document.createElement('button');
            pill.type = 'button';
            pill.className = `segment-pill ${isInitVis ? 'active' : 'hidden-seg'}`;
            pill.setAttribute('data-tab3-id', seg.id);
            pill.style.setProperty('--pill-color', seg.color_hex || '#38bdf8');
            pill.title = `${seg.name} - Cliquer pour masquer / afficher`;
            pill.innerHTML = `
                <span class="segment-pill-eye">${isInitVis ? '👁️' : '🚫'}</span>
                <span class="segment-pill-dot" style="background:${seg.color_hex};box-shadow:0 0 6px ${seg.color_hex};"></span>
                <span class="segment-pill-name" style="font-weight:700;">${seg.name}</span>
            `;

            pill.addEventListener('click', () => {
                if (!vesselsViewerInstance) return;
                const isVis = vesselsViewerInstance.toggleMeshVisibility(seg.id);
                pill.classList.toggle('active', isVis);
                pill.classList.toggle('hidden-seg', !isVis);
                const eye = pill.querySelector('.segment-pill-eye');
                if (eye) eye.textContent = isVis ? '👁️' : '🚫';
            });

            pillsContainer.appendChild(pill);
        });

        const syncPillState = (segId, vis) => {
            vesselsViewerInstance.setMeshVisibility(segId, vis);
            const p = pillsContainer.querySelector(`[data-tab3-id="${segId}"]`);
            if (p) {
                p.classList.toggle('active', vis);
                p.classList.toggle('hidden-seg', !vis);
                const eye = p.querySelector('.segment-pill-eye');
                if (eye) eye.textContent = vis ? '👁️' : '🚫';
            }
        };

        const btnToggleSubbranches = document.getElementById('tab3BtnToggleSubbranches');
        if (btnToggleSubbranches) {
            let subModeActive = false;
            btnToggleSubbranches.onclick = () => {
                if (!vesselsViewerInstance) return;
                subModeActive = !subModeActive;
                const subIds = ['hepatic_vein_right', 'hepatic_vein_middle', 'hepatic_vein_left'];
                const mainIds = ['hepatic_vein'];

                if (subModeActive) {
                    mainIds.forEach(id => syncPillState(id, false));
                    subIds.forEach(id => syncPillState(id, true));
                    btnToggleSubbranches.classList.add('active');
                    btnToggleSubbranches.textContent = '🌳 Revenir au Tronc Global (VSH)';
                } else {
                    subIds.forEach(id => syncPillState(id, false));
                    mainIds.forEach(id => syncPillState(id, true));
                    btnToggleSubbranches.classList.remove('active');
                    btnToggleSubbranches.textContent = '🌿 Mode 3 VSH (RHV / VHM / LHV)';
                }
            };
        }

        const btnShowAll = document.getElementById('tab3BtnShowAllVessels');
        const btnHideAll = document.getElementById('tab3BtnHideAllVessels');

        if (btnShowAll) {
            btnShowAll.onclick = () => {
                if (!vesselsViewerInstance) return;
                segmentsList.forEach(seg => {
                    syncPillState(seg.id, !seg.is_subbranch);
                });
            };
        }

        if (btnHideAll) {
            btnHideAll.onclick = () => {
                if (!vesselsViewerInstance) return;
                segmentsList.forEach(seg => {
                    syncPillState(seg.id, false);
                });
            };
        }
    }

    function setupTab3ViewerToolbar() {
        // Vues anatomiques
        document.querySelectorAll('.tab3-view-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const view = btn.getAttribute('data-view');
                vesselsViewerInstance?.setAnatomicalView(view);
            });
        });

        // Opacités parenchyme (Curseur continu + boutons préréglés Tab 3)
        const applyTab3Opacity = (opFloat) => {
            if (!vesselsViewerInstance) return;
            const clamped = Math.max(0.0, Math.min(1.0, opFloat));
            if (clamped <= 0.005) {
                vesselsViewerInstance.setParenchymaOpacity(0.0);
                vesselsViewerInstance.setIsolatedVascularView(true);
            } else {
                vesselsViewerInstance.setIsolatedVascularView(false);
                vesselsViewerInstance.setParenchymaOpacity(clamped);
            }
            const pct = Math.round(clamped * 100);
            const slider3 = document.getElementById('tab3SliderParenchymaOpacity');
            const lbl3 = document.getElementById('tab3LblParenchymaOpacity');
            if (slider3) slider3.value = pct;
            if (lbl3) lbl3.textContent = `${pct}%`;
            document.querySelectorAll('.tab3-opacity-btn').forEach(b => {
                const bOp = parseFloat(b.getAttribute('data-opacity'));
                b.classList.toggle('active', Math.abs(bOp - clamped) < 0.03);
            });
        };

        const tab3SliderOp = document.getElementById('tab3SliderParenchymaOpacity');
        if (tab3SliderOp) {
            tab3SliderOp.addEventListener('input', (e) => {
                const pct = parseFloat(e.target.value);
                applyTab3Opacity(isNaN(pct) ? 0.18 : pct / 100.0);
            });
        }

        document.querySelectorAll('.tab3-opacity-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const op = parseFloat(btn.getAttribute('data-opacity'));
                applyTab3Opacity(isNaN(op) ? 0.18 : op);
            });
        });

        // Utilitaires
        document.getElementById('tab3BtnResetView')?.addEventListener('click', () => {
            vesselsViewerInstance?.resetView();
        });
        document.getElementById('tab3BtnToggleRotate')?.addEventListener('click', () => {
            vesselsViewerInstance?.toggleAutoRotate();
        });
        document.getElementById('tab3BtnCapture3D')?.addEventListener('click', () => {
            if (!vesselsViewerInstance) return;
            const dataUrl = vesselsViewerInstance.captureScreenshot();
            const a = document.createElement('a');
            a.href = dataUrl;
            a.download = `vue_vaisseaux_3d_${currentJobId || 'capture'}.png`;
            a.click();
        });

        const quickMprBtn = document.getElementById('tab3BtnQuickMpr');
        if (quickMprBtn) {
            quickMprBtn.onclick = () => {
                const mprBtn = document.querySelector('[data-tab="mpr"]');
                if (mprBtn) mprBtn.click();
            };
        }

        // Correction interactive par clic 3D sur une branche vasculaire
        let lastClickedVesselHit = null;
        const clickedNameEl = document.getElementById('tab3ClickedStructName');
        const clickedCoordsEl = document.getElementById('tab3ClickedCoords');
        const actionsGroup = document.getElementById('tab3ClickActionsGroup');
        const selTarget = document.getElementById('tab3ReassignTarget');
        const btnApplyCorr = document.getElementById('tab3BtnApplyCorrection');
        const btnRefineCorr = document.getElementById('tab3BtnRefineAfterCorrection');
        const btnClearCorr = document.getElementById('tab3BtnClearCorrectionHighlight');

        if (vesselsViewerInstance) {
            vesselsViewerInstance.onMeshClick = (hit) => {
                if (!hit) {
                    vesselsViewerInstance.highlightMesh(null);
                    if (clickedNameEl) clickedNameEl.textContent = "Cliquez sur une branche vasculaire en 3D pour l'identifier ou la renommer";
                    if (clickedCoordsEl) clickedCoordsEl.textContent = "Sélectionnez une branche mal classée (ex. VSH classée en Porte), renommez-la puis relancez l'affinage 3D.";
                    if (actionsGroup) actionsGroup.style.display = 'none';
                    lastClickedVesselHit = null;
                    return;
                }
                lastClickedVesselHit = hit;
                vesselsViewerInstance.highlightMesh(hit.meshId);
                if (clickedNameEl) {
                    clickedNameEl.innerHTML = `<span style="color:${hit.colorHex || '#fbbf24'};">● ${escapeHtml(hit.meshName)}</span>`;
                }
                if (clickedCoordsEl && hit.pointLPS) {
                    clickedCoordsEl.textContent = `Point cliqué (LPS) : X=${hit.pointLPS[0].toFixed(1)} mm, Y=${hit.pointLPS[1].toFixed(1)} mm, Z=${hit.pointLPS[2].toFixed(1)} mm — Choisissez le vrai nom anatomique :`;
                }
                if (selTarget) {
                    // Pré-sélectionner l'alternative logique (ex: si Porte -> VSH, si VSH -> Porte)
                    if (hit.meshId.includes('portal')) selTarget.value = 'hepatic_vein';
                    else if (hit.meshId.includes('hepatic_vein')) selTarget.value = 'portal_vein';
                    else selTarget.value = hit.meshId;
                }
                if (actionsGroup) actionsGroup.style.display = 'flex';
            };
        }

        if (btnClearCorr) {
            btnClearCorr.onclick = () => {
                lastClickedVesselHit = null;
                vesselsViewerInstance?.highlightMesh(null);
                if (clickedNameEl) clickedNameEl.textContent = "Cliquez sur une branche vasculaire en 3D pour l'identifier ou la renommer";
                if (clickedCoordsEl) clickedCoordsEl.textContent = "Sélectionnez une branche mal classée (ex. VSH classée en Porte), renommez-la puis relancez l'affinage 3D.";
                if (actionsGroup) actionsGroup.style.display = 'none';
            };
        }

        const selActionMode = document.getElementById('tab3ReassignAction');
        const cutRadiusBox = document.getElementById('tab3CutRadiusBox');
        const sliderCutRadius = document.getElementById('tab3SliderCutRadius');
        const lblCutRadius = document.getElementById('tab3LblCutRadius');
        const btnResetAllCorr = document.getElementById('tab3BtnResetAllCorrections');

        if (selActionMode && cutRadiusBox) {
            selActionMode.onchange = () => {
                cutRadiusBox.style.display = (selActionMode.value === 'split_downstream') ? 'flex' : 'none';
            };
        }
        if (sliderCutRadius && lblCutRadius) {
            sliderCutRadius.oninput = (e) => {
                lblCutRadius.textContent = `${e.target.value} mm`;
            };
        }

        if (btnApplyCorr) {
            btnApplyCorr.onclick = async () => {
                if (!currentJobId || !lastClickedVesselHit) return;
                const targetId = selTarget ? selTarget.value : 'hepatic_vein';
                if (targetId === lastClickedVesselHit.meshId) {
                    alert("La structure cible est identique à la structure actuelle. Choisissez un autre nom.");
                    return;
                }
                btnApplyCorr.disabled = true;
                btnApplyCorr.textContent = '⏳ Réattribution...';
                try {
                    const actionMode = selActionMode?.value || 'reassign_branch';
                    const radiusMm = parseFloat(sliderCutRadius?.value || 18);
                    const res = await fetch(`/api/job/${currentJobId}/reassign-vessel-component`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            source_id: lastClickedVesselHit.meshId,
                            target_id: targetId,
                            click_lps: lastClickedVesselHit.pointLPS,
                            action_mode: actionMode,
                            radius_mm: radiusMm,
                            move_whole_structure: false
                        })
                    });
                    const data = await res.json();
                    if (!res.ok) throw new Error(data.detail || "Échec de la réattribution");

                    const mvCount = data.reassignment?.moved_triangles || 0;
                    if (clickedCoordsEl) {
                        clickedCoordsEl.innerHTML = `<span style="color:#34d399;">✅ ${mvCount.toLocaleString('fr-FR')} facettes déplacées vers <strong>${escapeHtml(targetId)}</strong> et mémorisées pour l'affinage 3D.</span>`;
                    }
                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: data.vessels || [] });
                    if (data.advanced_liver_analysis) {
                        if (currentResultData) currentResultData.advanced_liver_analysis = data.advanced_liver_analysis;
                        renderAdvancedLiverDashboard(data.advanced_liver_analysis);
                    }
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    alert("Erreur lors de la réattribution : " + err.message);
                } finally {
                    btnApplyCorr.disabled = false;
                    btnApplyCorr.textContent = '✅ Renommer cette branche';
                }
            };
        }

        if (btnRefineCorr) {
            btnRefineCorr.onclick = () => {
                const btnRecalc = document.getElementById('tab3BtnRecalculate');
                if (btnRecalc) btnRecalc.click();
            };
        }

        if (btnResetAllCorr) {
            btnResetAllCorr.onclick = async () => {
                if (!currentJobId) return;
                btnResetAllCorr.disabled = true;
                try {
                    await fetch(`/api/job/${currentJobId}/vessel-corrections`, { method: 'DELETE' });
                    if (clickedCoordsEl) {
                        clickedCoordsEl.innerHTML = `<span style="color:#fbbf24;">🔄 Corrections manuelles effacées — relance de la reconstruction automatique...</span>`;
                    }
                    const btnRecalc = document.getElementById('tab3BtnRecalculate');
                    if (btnRecalc) btnRecalc.click();
                } catch (err) {
                    alert("Erreur lors de la réinitialisation : " + err.message);
                } finally {
                    btnResetAllCorr.disabled = false;
                }
            };
        }

        // =========================================================================
        // OUTIL CISEAUX / LASSO 3D DIRECT SUR LA RECONSTRUCTION 3D
        // =========================================================================
        const btnToggle3DLasso = document.getElementById('tab3BtnToggle3DLasso');
        const btnExit3DLasso = document.getElementById('tab3BtnExit3DLasso');
        const btnUndo3DLasso = document.getElementById('tab3BtnUndo3DLasso');
        const lasso3DBanner = document.getElementById('tab3Lasso3DBanner');
        const lasso3DOverlay = document.getElementById('vesselsLasso3DOverlay');
        const lasso3DFloatingBar = document.getElementById('tab3Lasso3DFloatingBar');
        const lasso3DCountBadge = document.getElementById('tab3Lasso3DCountBadge');
        const lasso3DSourceSelect = document.getElementById('tab3Lasso3DSourceSelect');
        const lasso3DDepthSelect = document.getElementById('tab3Lasso3DDepthSelect');
        const lasso3DTargetSelect = document.getElementById('tab3Lasso3DTargetSelect');
        const btnLasso3DRemove = document.getElementById('tab3BtnLasso3DRemove');
        const btnLasso3DRename = document.getElementById('tab3BtnLasso3DRename');
        const btnLasso3DClear = document.getElementById('tab3BtnLasso3DClear');

        let is3DLassoMode = false;
        let isDrawing3DLasso = false;
        let lasso3DPoints = []; // [{ x, y, ndcX, ndcY }]

        // =========================================================================
        // OUTIL PINCEAU 3D DIRECT DANS LE MODÈLE 3D
        // =========================================================================
        const btnToggle3DBrush = document.getElementById('tab3BtnBrush3D');
        const btnExit3DBrush = document.getElementById('tab3BtnExit3DBrush');
        const brush3DBanner = document.getElementById('tab3Brush3DBanner');
        const brush3DFloatingBar = document.getElementById('tab3Brush3DFloatingBar');
        const brush3DCountBadge = document.getElementById('tab3Brush3DCountBadge');
        const brush3DTargetSelect = document.getElementById('tab3Brush3DTargetSelect');
        const brush3DRadiusSlider = document.getElementById('tab3Brush3DRadius');
        const brush3DRadiusLbl = document.getElementById('tab3Brush3DRadiusLbl');
        const btnBrush3DApply = document.getElementById('tab3BtnBrush3DApply');
        const btnBrush3DClear = document.getElementById('tab3BtnBrush3DClear');

        let is3DBrushMode = false;
        let isDrawing3DBrush = false;
        let brush3DScreenStrokes = []; // [[{ x, y }, ...], ...]
        let brush3DLpsStrokes = [];    // [[[lx, ly, lz], ...], ...]
        let brush3DActiveNdcZ = null;

        if (brush3DRadiusSlider && brush3DRadiusLbl) {
            brush3DRadiusSlider.oninput = () => {
                const r = parseFloat(brush3DRadiusSlider.value) || 2.8;
                brush3DRadiusLbl.textContent = `${(r * 2).toFixed(1)} mm`;
            };
        }

        function drawBrush3DOverlay() {
            if (!lasso3DOverlay) return;
            syncLasso3DOverlaySize();
            const ctx = lasso3DOverlay.getContext('2d');
            if (!ctx) return;
            ctx.clearRect(0, 0, lasso3DOverlay.width, lasso3DOverlay.height);

            const targetId = brush3DTargetSelect ? brush3DTargetSelect.value : 'portal_vein';
            const colorMap = {
                portal_vein: '#c084fc',
                hepatic_vein: '#38bdf8',
                hepatic_artery: '#ef4444',
                liver_tumour: '#f59e0b'
            };
            const strokeColor = colorMap[targetId] || '#c084fc';

            if (!brush3DScreenStrokes || brush3DScreenStrokes.length === 0) {
                if (brush3DFloatingBar) brush3DFloatingBar.style.display = 'none';
                return;
            }

            ctx.save();
            ctx.strokeStyle = strokeColor;
            ctx.lineCap = 'round';
            ctx.lineJoin = 'round';
            ctx.lineWidth = 10;
            ctx.globalAlpha = 0.85;
            brush3DScreenStrokes.forEach(stroke => {
                if (!stroke || stroke.length === 0) return;
                ctx.beginPath();
                stroke.forEach((p, idx) => {
                    if (idx === 0) ctx.moveTo(p.x, p.y);
                    else ctx.lineTo(p.x, p.y);
                });
                if (stroke.length === 1) {
                    ctx.arc(stroke[0].x, stroke[0].y, 5, 0, Math.PI * 2);
                    ctx.fillStyle = strokeColor;
                    ctx.fill();
                } else {
                    ctx.stroke();
                }
            });
            ctx.restore();

            if (!isDrawing3DBrush && brush3DLpsStrokes.length > 0) {
                if (brush3DCountBadge) {
                    brush3DCountBadge.textContent = `🖌️ ${brush3DLpsStrokes.length} tracé(s) 3D prêt(s)`;
                    brush3DCountBadge.style.color = strokeColor;
                }
                if (brush3DFloatingBar) brush3DFloatingBar.style.display = 'flex';
            } else if (brush3DFloatingBar) {
                brush3DFloatingBar.style.display = 'none';
            }
        }

        function set3DBrushMode(active) {
            if (active && is3DLassoMode) set3DLassoMode(false);
            is3DBrushMode = !!active;
            isDrawing3DBrush = false;
            brush3DScreenStrokes = [];
            brush3DLpsStrokes = [];
            brush3DActiveNdcZ = null;
            if (vesselsViewerInstance) {
                vesselsViewerInstance.lasso3DActive = is3DBrushMode;
                if (is3DBrushMode) vesselsViewerInstance.autoRotate = false;
            }
            if (btnToggle3DBrush) {
                btnToggle3DBrush.classList.toggle('active', is3DBrushMode);
                btnToggle3DBrush.style.background = is3DBrushMode ? 'rgba(192, 132, 252, 0.25)' : '';
            }
            if (brush3DBanner) brush3DBanner.style.display = is3DBrushMode ? 'flex' : 'none';
            if (lasso3DOverlay && !is3DLassoMode) {
                lasso3DOverlay.style.display = is3DBrushMode ? 'block' : 'none';
                if (is3DBrushMode) drawBrush3DOverlay();
            }
            if (!is3DBrushMode && brush3DFloatingBar) {
                brush3DFloatingBar.style.display = 'none';
            }
        }

        if (btnToggle3DBrush) {
            btnToggle3DBrush.onclick = () => set3DBrushMode(!is3DBrushMode);
        }
        if (btnExit3DBrush) {
            btnExit3DBrush.onclick = () => set3DBrushMode(false);
        }
        if (btnBrush3DClear) {
            btnBrush3DClear.onclick = () => {
                brush3DScreenStrokes = [];
                brush3DLpsStrokes = [];
                drawBrush3DOverlay();
            };
        }
        if (brush3DTargetSelect) {
            brush3DTargetSelect.onchange = () => drawBrush3DOverlay();
        }
        if (btnBrush3DApply) {
            btnBrush3DApply.onclick = async () => {
                if (!currentJobId || brush3DLpsStrokes.length === 0) return;
                const targetId = brush3DTargetSelect ? brush3DTargetSelect.value : 'portal_vein';
                const radiusMm = brush3DRadiusSlider ? (parseFloat(brush3DRadiusSlider.value) || 2.8) : 2.8;
                const origHtml = btnBrush3DApply.innerHTML;
                btnBrush3DApply.disabled = true;
                btnBrush3DApply.innerHTML = '⏳ Ajout 3D...';
                try {
                    const res = await fetch(`/api/job/${currentJobId}/brush-3d-paint`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            target_id: targetId,
                            strokes_lps: brush3DLpsStrokes,
                            radius_mm: radiusMm,
                            append_existing: true
                        })
                    });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec du dessin Pinceau 3D");

                    brush3DScreenStrokes = [];
                    brush3DLpsStrokes = [];
                    drawBrush3DOverlay();

                    if (clickedCoordsEl) {
                        clickedCoordsEl.innerHTML = `<span style="color:#34d399;">✅ Pinceau 3D : <strong>${escapeHtml(d.brush_3d?.label || targetId)}</strong> mis à jour (+${d.brush_3d?.added_triangles || 0} facettes lisses).</span>`;
                    }
                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] }, true);
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    alert("Erreur Pinceau 3D : " + err.message);
                } finally {
                    btnBrush3DApply.disabled = false;
                    btnBrush3DApply.innerHTML = origHtml;
                }
            };
        }

        function syncLasso3DOverlaySize() {
            if (!lasso3DOverlay) return;
            const rect = lasso3DOverlay.getBoundingClientRect();
            if (rect.width > 0 && rect.height > 0) {
                if (lasso3DOverlay.width !== Math.round(rect.width) || lasso3DOverlay.height !== Math.round(rect.height)) {
                    lasso3DOverlay.width = Math.round(rect.width);
                    lasso3DOverlay.height = Math.round(rect.height);
                }
            }
        }

        function getActiveLasso3DSourceIds() {
            const val = lasso3DSourceSelect ? lasso3DSourceSelect.value : '__visible__';
            if (val && val !== '__visible__') {
                return [val];
            }
            if (!vesselsViewerInstance || !vesselsViewerInstance.meshes) return [];
            return vesselsViewerInstance.meshes
                .filter(m => m.visible && m.is_vessel)
                .map(m => m.id);
        }

        function drawLasso3DOverlay() {
            if (!lasso3DOverlay) return;
            syncLasso3DOverlaySize();
            const ctx = lasso3DOverlay.getContext('2d');
            if (!ctx) return;
            ctx.clearRect(0, 0, lasso3DOverlay.width, lasso3DOverlay.height);

            if (!lasso3DPoints || lasso3DPoints.length === 0) {
                if (lasso3DFloatingBar) lasso3DFloatingBar.style.display = 'none';
                return;
            }

            ctx.save();
            ctx.beginPath();
            lasso3DPoints.forEach((p, idx) => {
                if (idx === 0) ctx.moveTo(p.x, p.y);
                else ctx.lineTo(p.x, p.y);
            });
            if (lasso3DPoints.length >= 3) {
                ctx.closePath();
                ctx.fillStyle = 'rgba(245, 158, 11, 0.24)';
                ctx.fill();
            }
            ctx.strokeStyle = '#fbbf24';
            ctx.lineWidth = 2.4;
            ctx.setLineDash(isDrawing3DLasso ? [5, 3] : []);
            ctx.stroke();

            lasso3DPoints.forEach((p, idx) => {
                if (idx === 0 || idx === lasso3DPoints.length - 1 || idx % 5 === 0) {
                    ctx.beginPath();
                    ctx.arc(p.x, p.y, idx === 0 ? 4.5 : 2.5, 0, Math.PI * 2);
                    ctx.fillStyle = idx === 0 ? '#ffffff' : '#fbbf24';
                    ctx.fill();
                }
            });
            ctx.restore();

            if (!isDrawing3DLasso && lasso3DPoints.length >= 3) {
                const polyNdc = lasso3DPoints.map(p => [p.ndcX, p.ndcY]);
                const srcIds = getActiveLasso3DSourceIds();
                const triCount = vesselsViewerInstance ? vesselsViewerInstance.countTrianglesInLassoNDC(polyNdc, srcIds) : 0;
                if (lasso3DCountBadge) {
                    lasso3DCountBadge.textContent = `✂️ ${triCount.toLocaleString('fr-FR')} facette(s) 3D sélectionnée(s)`;
                    lasso3DCountBadge.style.color = triCount > 0 ? '#fbbf24' : '#f87171';
                }
                if (lasso3DFloatingBar) lasso3DFloatingBar.style.display = 'flex';
            } else if (lasso3DFloatingBar) {
                lasso3DFloatingBar.style.display = 'none';
            }
        }

        function set3DLassoMode(active) {
            if (active && is3DBrushMode) set3DBrushMode(false);
            is3DLassoMode = !!active;
            isDrawing3DLasso = false;
            lasso3DPoints = [];
            if (vesselsViewerInstance) {
                vesselsViewerInstance.lasso3DActive = is3DLassoMode;
                if (is3DLassoMode) vesselsViewerInstance.autoRotate = false;
            }
            if (btnToggle3DLasso) {
                btnToggle3DLasso.classList.toggle('active', is3DLassoMode);
                btnToggle3DLasso.style.background = is3DLassoMode ? 'rgba(245, 158, 11, 0.25)' : '';
            }
            if (lasso3DBanner) lasso3DBanner.style.display = is3DLassoMode ? 'flex' : 'none';
            if (lasso3DOverlay) {
                lasso3DOverlay.style.display = is3DLassoMode ? 'block' : 'none';
                drawLasso3DOverlay();
            }
            if (!is3DLassoMode && lasso3DFloatingBar) {
                lasso3DFloatingBar.style.display = 'none';
            }
            // Si une branche avait été cliquée juste avant, pré-cibler cette structure dans le filtre
            if (is3DLassoMode && lastClickedVesselHit && lasso3DSourceSelect) {
                const exists = Array.from(lasso3DSourceSelect.options).some(o => o.value === lastClickedVesselHit.meshId);
                if (exists) lasso3DSourceSelect.value = lastClickedVesselHit.meshId;
            }
        }

        if (btnToggle3DLasso) {
            btnToggle3DLasso.onclick = () => set3DLassoMode(!is3DLassoMode);
        }
        if (btnExit3DLasso) {
            btnExit3DLasso.onclick = () => set3DLassoMode(false);
        }
        if (btnLasso3DClear) {
            btnLasso3DClear.onclick = () => {
                lasso3DPoints = [];
                drawLasso3DOverlay();
            };
        }
        if (lasso3DSourceSelect) {
            lasso3DSourceSelect.onchange = () => drawLasso3DOverlay();
        }

        if (lasso3DOverlay) {
            let forwardingCameraDrag = false;

            lasso3DOverlay.addEventListener('mousedown', (e) => {
                if (!is3DLassoMode && !is3DBrushMode) return;
                // Clic droit ou Alt/Shift + clic gauche : permet de tourner/déplacer la caméra 3D !
                if (e.button === 2 || e.altKey || e.shiftKey) {
                    forwardingCameraDrag = true;
                    if (is3DLassoMode) {
                        lasso3DPoints = [];
                        drawLasso3DOverlay();
                    }
                    if (vesselsViewerInstance) {
                        vesselsViewerInstance.isDragging = true;
                        vesselsViewerInstance.isPanning = (e.button === 2 || e.shiftKey);
                        vesselsViewerInstance.lastMouseX = e.clientX;
                        vesselsViewerInstance.lastMouseY = e.clientY;
                    }
                    return;
                }
                if (e.button !== 0) return;

                syncLasso3DOverlaySize();
                const rect = lasso3DOverlay.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;

                if (is3DBrushMode) {
                    if (!vesselsViewerInstance) return;
                    const res3d = vesselsViewerInstance.screenPointToLps3D(e.clientX, e.clientY, null);
                    if (!res3d) return;
                    isDrawing3DBrush = true;
                    brush3DActiveNdcZ = res3d.ndcZ;
                    brush3DScreenStrokes.push([{ x, y }]);
                    brush3DLpsStrokes.push([res3d.lps]);
                    drawBrush3DOverlay();
                    return;
                }

                const ndcX = (x / Math.max(1, rect.width)) * 2.0 - 1.0;
                const ndcY = 1.0 - (y / Math.max(1, rect.height)) * 2.0;

                isDrawing3DLasso = true;
                lasso3DPoints = [{ x, y, ndcX, ndcY }];
                drawLasso3DOverlay();
            });

            window.addEventListener('mousemove', (e) => {
                if (!lasso3DOverlay) return;
                if (is3DBrushMode && isDrawing3DBrush) {
                    const rect = lasso3DOverlay.getBoundingClientRect();
                    const x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
                    const y = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
                    const curScr = brush3DScreenStrokes[brush3DScreenStrokes.length - 1];
                    const last = curScr[curScr.length - 1];
                    if (!last || Math.hypot(x - last.x, y - last.y) >= 4) {
                        const res3d = vesselsViewerInstance?.screenPointToLps3D(e.clientX, e.clientY, brush3DActiveNdcZ);
                        if (res3d) {
                            curScr.push({ x, y });
                            brush3DLpsStrokes[brush3DLpsStrokes.length - 1].push(res3d.lps);
                            drawBrush3DOverlay();
                        }
                    }
                    return;
                }
                if (!is3DLassoMode || !isDrawing3DLasso) return;
                const rect = lasso3DOverlay.getBoundingClientRect();
                const x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
                const y = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
                const last = lasso3DPoints[lasso3DPoints.length - 1];
                if (!last || Math.hypot(x - last.x, y - last.y) >= 3) {
                    const ndcX = (x / Math.max(1, rect.width)) * 2.0 - 1.0;
                    const ndcY = 1.0 - (y / Math.max(1, rect.height)) * 2.0;
                    lasso3DPoints.push({ x, y, ndcX, ndcY });
                    drawLasso3DOverlay();
                }
            });

            window.addEventListener('mouseup', () => {
                if (forwardingCameraDrag) {
                    forwardingCameraDrag = false;
                    if (vesselsViewerInstance) vesselsViewerInstance.isDragging = false;
                }
                if (isDrawing3DBrush) {
                    isDrawing3DBrush = false;
                    brush3DActiveNdcZ = null;
                    drawBrush3DOverlay();
                }
                if (isDrawing3DLasso) {
                    isDrawing3DLasso = false;
                    drawLasso3DOverlay();
                }
            });

            lasso3DOverlay.addEventListener('contextmenu', (e) => e.preventDefault());

            lasso3DOverlay.addEventListener('wheel', (e) => {
                e.preventDefault();
                if (!vesselsViewerInstance) return;
                lasso3DPoints = [];
                drawLasso3DOverlay();
                const zoomSpeed = vesselsViewerInstance.camera.distance * 0.001;
                vesselsViewerInstance.camera.distance += e.deltaY * zoomSpeed;
                vesselsViewerInstance.camera.distance = Math.max(
                    vesselsViewerInstance.camera.minDistance,
                    Math.min(vesselsViewerInstance.camera.maxDistance, vesselsViewerInstance.camera.distance)
                );
            }, { passive: false });
        }

        async function executeLasso3DEdit(targetId) {
            if (!currentJobId || !vesselsViewerInstance) return;
            if (!lasso3DPoints || lasso3DPoints.length < 3) {
                alert("Tracez d'abord une boucle au Lasso autour de la partie du vaisseau sur le modèle 3D.");
                return;
            }
            const polyNdc = lasso3DPoints.map(p => [p.ndcX, p.ndcY]);
            const { mvp, sceneTransform } = vesselsViewerInstance.getMvpAndSceneTransform();
            const sourceIds = getActiveLasso3DSourceIds();
            const depthMode = lasso3DDepthSelect ? lasso3DDepthSelect.value : 'through';

            if (btnLasso3DRemove) btnLasso3DRemove.disabled = true;
            if (btnLasso3DRename) btnLasso3DRename.disabled = true;
            if (lasso3DCountBadge) {
                lasso3DCountBadge.style.color = '#38bdf8';
                lasso3DCountBadge.textContent = targetId === '__discard__'
                    ? '⏳ Découpe 3D en cours...'
                    : '⏳ Renommage 3D en cours...';
            }

            try {
                const res = await fetch(`/api/job/${currentJobId}/lasso-3d-edit`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        polygon_ndc: polyNdc,
                        mvp: mvp,
                        scene_transform: sceneTransform,
                        source_ids: sourceIds,
                        target_id: targetId,
                        depth_mode: depthMode
                    })
                });
                const d = await res.json();
                if (!res.ok) throw new Error(d.detail || "Échec de l'opération Ciseaux / Lasso 3D");

                const count = d.lasso_edit?.affected_triangles ?? 0;
                lasso3DPoints = [];
                drawLasso3DOverlay();

                if (btnUndo3DLasso) btnUndo3DLasso.style.display = 'inline-flex';
                if (clickedCoordsEl) {
                    const actionTxt = targetId === '__discard__'
                        ? `supprimées de la reconstruction 3D`
                        : `renommées vers <strong>${escapeHtml(targetId)}</strong>`;
                    clickedCoordsEl.innerHTML = `<span style="color:#34d399;">✅ Ciseaux 3D : <strong>${count.toLocaleString('fr-FR')}</strong> facettes ${actionTxt}.</span>`;
                }

                await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] }, true);
                if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
            } catch (err) {
                alert("Erreur Ciseaux / Lasso 3D : " + err.message);
            } finally {
                if (btnLasso3DRemove) btnLasso3DRemove.disabled = false;
                if (btnLasso3DRename) btnLasso3DRename.disabled = false;
            }
        }

        if (btnLasso3DRemove) {
            btnLasso3DRemove.onclick = () => executeLasso3DEdit('__discard__');
        }
        if (btnLasso3DRename) {
            btnLasso3DRename.onclick = () => {
                const tgt = lasso3DTargetSelect ? lasso3DTargetSelect.value : 'portal_vein';
                executeLasso3DEdit(tgt);
            };
        }
        if (btnUndo3DLasso) {
            btnUndo3DLasso.onclick = async () => {
                if (!currentJobId) return;
                btnUndo3DLasso.disabled = true;
                try {
                    const res = await fetch(`/api/job/${currentJobId}/undo-lasso-3d-edit`, { method: 'POST' });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec de l'annulation");
                    if (clickedCoordsEl) {
                        clickedCoordsEl.innerHTML = `<span style="color:#fbbf24;">↩️ Dernière découpe / réattribution 3D annulée.</span>`;
                    }
                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] }, true);
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    alert("Erreur lors de l'annulation : " + err.message);
                } finally {
                    btnUndo3DLasso.disabled = false;
                }
            };
        }

        window.addEventListener('keydown', (ev) => {
            if (!is3DLassoMode || !lasso3DPoints || lasso3DPoints.length < 3) return;
            if (ev.key === 'Delete' || ev.key === 'Backspace') {
                ev.preventDefault();
                executeLasso3DEdit('__discard__');
            } else if (ev.key === 'Escape') {
                lasso3DPoints = [];
                drawLasso3DOverlay();
            }
        });
    }

    let tab3ActiveEngine = 'openpvhv';

    async function refreshOpenPVHVStatus() {
        const badge = document.getElementById('openpvhvEngineBadge');
        const statusText = document.getElementById('openpvhvWeightsStatusText');
        try {
            const res = await fetch('/api/openpvhv/status');
            if (!res.ok) return;
            const d = await res.json();
            const mlx = d.mlx_status || {};
            if (badge) {
                if (mlx.available) {
                    badge.textContent = `🍎 GPU Metal MLX Actif (nnunet-mlx ${mlx.nnunet_mlx_version || ''})`;
                } else {
                    badge.textContent = d.weights_installed
                        ? '✅ Poids nnU-Net v2 Installés'
                        : (d.nnunetv2_installed ? `⚡ nnU-Net v${d.nnunetv2_version || '2'} + HVM Actif` : '🧬 Topologie HVM Active');
                }
            }
            if (statusText) {
                if (mlx.available) {
                    const models = mlx.models || {};
                    const readyNames = Object.values(models).filter(m => m && m.ready).map(m => m.name.split(' (')[0]);
                    statusText.innerHTML = `<span style="color:#34d399;font-weight:700;">● Accélération GPU Apple Silicon (MedMLX / nnunet-mlx ${escapeHtml(mlx.nnunet_mlx_version || '')} • MLX ${escapeHtml(mlx.mlx_version || '')}) :</span> Modèles <code>.safetensors</code> prêts sur GPU Metal : <strong>${escapeHtml(readyNames.join(' • ') || 'OpenPVHV-MLX')}</strong>.`;
                } else if (d.weights_installed) {
                    statusText.innerHTML = `<span style="color:#34d399;">● Poids OpenPVHV détectés :</span> <code>${d.weights_folder}</code> — Inférence nnU-Net v2 + Couinaud active.`;
                } else {
                    statusText.innerHTML = `<span style="color:#38bdf8;">● Environnement 3D Slicer :</span> PyTorch ${d.torch_version || '2.2'} &amp; nnU-Net v${d.nnunetv2_version || '2.8.1'} prêts — Séparation Géodésique 3D (Dijkstra) &amp; Scissures de Couinaud active.`;
                }
            }
        } catch (_) {}
    }

    function setupTab3AdjustmentEvents() {
        // Sélecteurs de moteur
        const btnEngineOpenPVHV = document.getElementById('tab3BtnEngineOpenPVHV');
        const btnEngineTotalSeg = document.getElementById('tab3BtnEngineTotalSeg');
        const btnEngineRVesselX = document.getElementById('tab3BtnEngineRVesselX');
        const btnEngineSegmentEditor = document.getElementById('tab3BtnEngineSegmentEditor');
        const panelOpenPVHV = document.getElementById('tab3PanelOpenPVHV');
        const panelTotalSeg = document.getElementById('tab3PanelTotalSeg');
        const panelRVesselX = document.getElementById('tab3PanelRVesselX');
        const panelSegmentEditor = document.getElementById('tab3PanelSegmentEditor');
        const sliceContainer = document.getElementById('tab3SliceInteractiveContainer');
        const recalcText = document.getElementById('tab3BtnRecalcText');

        function setTab3ActiveEngine(engine) {
            tab3ActiveEngine = engine;
            [btnEngineOpenPVHV, btnEngineTotalSeg, btnEngineRVesselX, btnEngineSegmentEditor].forEach(b => {
                if (b) {
                    b.classList.remove('active');
                    b.classList.add('btn-secondary');
                }
            });
            if (panelOpenPVHV) panelOpenPVHV.style.display = 'none';
            if (panelTotalSeg) panelTotalSeg.style.display = 'none';
            if (panelRVesselX) panelRVesselX.style.display = 'none';
            if (panelSegmentEditor) panelSegmentEditor.style.display = 'none';

            if (engine === 'openpvhv') {
                if (btnEngineOpenPVHV) {
                    btnEngineOpenPVHV.classList.add('active');
                    btnEngineOpenPVHV.classList.remove('btn-secondary');
                }
                if (panelOpenPVHV) panelOpenPVHV.style.display = 'block';
                if (recalcText) recalcText.textContent = 'Reconstruire avec OpenPVHV / HVM (Séparation Porte / VSH)';
                refreshOpenPVHVStatus();
            } else if (engine === 'totalsegmentator') {
                if (btnEngineTotalSeg) {
                    btnEngineTotalSeg.classList.add('active');
                    btnEngineTotalSeg.classList.remove('btn-secondary');
                }
                if (panelTotalSeg) panelTotalSeg.style.display = 'block';
                if (recalcText) recalcText.textContent = 'Recalculer les Maillages 3D Immédiatement';
            } else if (engine === 'rvesselx') {
                if (btnEngineRVesselX) {
                    btnEngineRVesselX.classList.add('active');
                    btnEngineRVesselX.classList.remove('btn-secondary');
                }
                if (panelRVesselX) panelRVesselX.style.display = 'block';
                if (recalcText) recalcText.textContent = 'Reconstruire avec SlicerRVXLiverSegmentation (R-Vessel-X)';
                if (currentJobId && !rvxSliceLoaded) {
                    loadRvxSlice(currentJobId, rvxCurrentSliceZ);
                }
            } else if (engine === 'segment_editor') {
                if (btnEngineSegmentEditor) {
                    btnEngineSegmentEditor.classList.add('active');
                    btnEngineSegmentEditor.classList.remove('btn-secondary');
                }
                if (panelSegmentEditor) panelSegmentEditor.style.display = 'block';
                if (recalcText) recalcText.textContent = 'Reconstruire avec Segment Editor (HU + Îlots)';
                if (currentJobId && !rvxSliceLoaded) {
                    loadRvxSlice(currentJobId, rvxCurrentSliceZ);
                }
            }
        }

        if (btnEngineOpenPVHV) btnEngineOpenPVHV.onclick = () => setTab3ActiveEngine('openpvhv');
        if (btnEngineTotalSeg) btnEngineTotalSeg.onclick = () => setTab3ActiveEngine('totalsegmentator');
        if (btnEngineRVesselX) btnEngineRVesselX.onclick = () => setTab3ActiveEngine('rvesselx');
        if (btnEngineSegmentEditor) btnEngineSegmentEditor.onclick = () => setTab3ActiveEngine('segment_editor');

        // Initialiser l'affichage du moteur par défaut (OpenPVHV)
        setTab3ActiveEngine(tab3ActiveEngine);

        // Sélecteur de sous-architecture (OpenPVHV / 3D-GCCN / livermask / Consensus)
        const selectVariant = document.getElementById('openpvhvSelectVariant');
        const cardTitle = document.getElementById('openpvhvCardTitle');
        const modelDescText = document.getElementById('openpvhvModelDescText');
        const gccnCrossingBox = document.getElementById('gccnCrossingControlBox');
        const gccnSliderCrossing = document.getElementById('gccnSliderCrossingAngle');
        const gccnLblCrossing = document.getElementById('gccnLblCrossingAngle');

        if (gccnSliderCrossing && gccnLblCrossing) {
            gccnSliderCrossing.oninput = (e) => {
                gccnLblCrossing.textContent = `${e.target.value}°`;
            };
        }

        if (selectVariant) {
            const updateVariantInfo = () => {
                const v = selectVariant.value;
                if (v === 'gccn_livs') {
                    if (cardTitle) cardTitle.textContent = '🕸️ 3D-GCCN / LiVS (Graph Connectivity Network)';
                    if (modelDescText) {
                        modelDescText.innerHTML = 'Graphe de connectivité tubulaire 3D <strong>G=(V,E)</strong> : calcule les vecteurs tangents locaux (PCA) et <strong>élague les faux ponts aux croisements orthogonaux PV/HV</strong> dans les segments V, VI, VII et VIII avant propagation par convolution sur graphe.';
                    }
                    if (recalcText) recalcText.textContent = 'Reconstruire avec 3D-GCCN / LiVS (Anti-Croisements PV/HV)';
                } else if (v === 'livermask') {
                    if (cardTitle) cardTitle.textContent = '🫁 livermask (ONNX / U-Net + Arbre Tubulaire)';
                    if (modelDescText) {
                        modelDescText.innerHTML = 'Modèle <strong>livermask</strong> (ONNX Runtime / U-Net) : filtrage morphologique des îlots tubulaires et séparation par conicité axiale Porte (Hile → Périphérie) vs VSH (Segments V/VI → Dôme VCI).';
                    }
                    if (recalcText) recalcText.textContent = 'Reconstruire avec livermask (ONNX + Conicité Couinaud)';
                } else if (v === 'ensemble_pvhv') {
                    if (cardTitle) cardTitle.textContent = '🏆 Consensus Multi-Modèles (OpenPVHV + 3D-GCCN + livermask)';
                    if (modelDescText) {
                        modelDescText.innerHTML = 'Vote majoritaire combinant simultanément <strong>OpenPVHV / HVM</strong>, <strong>3D-GCCN / LiVS</strong> et <strong>livermask</strong> sur chaque branche vasculaire 3D.';
                    }
                    if (recalcText) recalcText.textContent = 'Reconstruire par Consensus (OpenPVHV + 3D-GCCN + livermask)';
                } else {
                    if (cardTitle) cardTitle.textContent = '🧬 OpenPVHV / HVM (nnU-Net v2)';
                    if (modelDescText) {
                        modelDescText.innerHTML = 'Séparation anatomique dédiée <strong>Veine Porte (PV) vs Veines Sus-Hépatiques (HV)</strong> sans coupe plane horizontale : suivi géodésique 3D (Dijkstra intra-luminal) couplé aux plans scissuraux de Couinaud (Segments V/VI, IV/VIII, II/III).';
                    }
                    if (recalcText) recalcText.textContent = 'Reconstruire avec OpenPVHV / HVM (Séparation Porte / VSH)';
                }
            };
            selectVariant.onchange = updateVariantInfo;
        }

        // Curseur de sensibilité scissurale OpenPVHV
        const openpvhvSliderScissure = document.getElementById('openpvhvSliderScissure');
        const openpvhvLblScissure = document.getElementById('openpvhvLblScissure');
        if (openpvhvSliderScissure && openpvhvLblScissure) {
            openpvhvSliderScissure.oninput = (e) => {
                openpvhvLblScissure.textContent = `${parseFloat(e.target.value).toFixed(1)}x`;
            };
        }

        // Boutons Découpage Tumoral au Lasso, MedSAM2 1-Clic, Graines & Navigation par Sous-onglets (Onglet 4)
        const btnTumorLasso = document.getElementById('btnTumorCutoutLassoMode');
        const btnMedSAM2 = document.getElementById('btnMedSAM2TumorMode');
        const btnCtSeedArtery = document.getElementById('btnCtSeedModeArtery');
        const btnCtSeedPv = document.getElementById('btnCtSeedModePv');
        const btnCtSeedHv = document.getElementById('btnCtSeedModeHv');
        const btnCtTumor = document.getElementById('btnCtSeedModeTumor');
        const btnResetTumorCutout = document.getElementById('btnResetTumorCutout');
        const btnJumpToCtLasso = document.getElementById('btnJumpToCtLassoSubtab');
        const medsam2StatusMsg = document.getElementById('medsam2StatusMsg');
        const tumorCutoutControlsBar = document.getElementById('tumorCutoutControlsBar');
        const tumorCutoutHalfDepth = document.getElementById('tumorCutoutHalfDepth');
        const tumorCutoutHalfDepthLbl = document.getElementById('tumorCutoutHalfDepthLbl');
        const btnApplyTumorCutout = document.getElementById('btnApplyTumorCutout');
        const btnClearTumorLasso = document.getElementById('btnClearTumorLasso');

        function setCtToolMode(mode) {
            const prevMode = rvxActiveCategory;
            rvxActiveCategory = mode;
            const allModeBtns = [btnTumorLasso, btnMedSAM2, btnCtSeedArtery, btnCtSeedPv, btnCtSeedHv, btnCtTumor];
            allModeBtns.forEach(b => {
                if (b) b.classList.remove('active');
            });
            if (sliceContainer) sliceContainer.style.display = 'block';
            const badge = document.getElementById('rvxActiveModeBadge');

            if (['hepatic_artery', 'portal_vein', 'hepatic_vein'].includes(mode) && prevMode !== mode) {
                ['hepatic_artery', 'portal_vein', 'hepatic_vein'].forEach(c => {
                    if (c !== mode) rvxSeeds[c] = [];
                });
                if (typeof renderRvxSeedBadges === 'function') renderRvxSeedBadges();
                if (typeof drawRvxSliceCanvas === 'function') drawRvxSliceCanvas();
            }

            const vesselDrawModeBar = document.getElementById('vesselDrawModeBar');

            if (mode === 'tumor_cutout_lasso') {
                rvxActivePhase = 'portal';
                if (btnTumorLasso) btnTumorLasso.classList.add('active');
                if (tumorCutoutControlsBar) tumorCutoutControlsBar.style.display = 'block';
                if (vesselDrawModeBar) vesselDrawModeBar.style.display = 'none';
                if (badge) {
                    badge.textContent = '✂️ Mode Lasso Tumoral : Entourez la Tumeur (Phase Portale)';
                    badge.style.color = '#fbbf24';
                    badge.style.borderColor = 'rgba(245, 158, 11, 0.6)';
                }
                if (medsam2StatusMsg) {
                    medsam2StatusMsg.style.color = '#fbbf24';
                    medsam2StatusMsg.textContent = 'Dessinez un contour autour de la tumeur sur la coupe CT ci-dessous, puis cliquez sur « Découper ».';
                }
            } else if (mode === 'medsam2_tumor') {
                rvxActivePhase = 'portal';
                if (btnMedSAM2) btnMedSAM2.classList.add('active');
                if (tumorCutoutControlsBar) tumorCutoutControlsBar.style.display = 'none';
                if (vesselDrawModeBar) vesselDrawModeBar.style.display = 'none';
                if (badge) {
                    badge.textContent = '🎯 Mode MedSAM2 : Cliquez au centre de la tumeur (Phase Portale)';
                    badge.style.color = '#fbbf24';
                    badge.style.borderColor = 'rgba(245, 158, 11, 0.5)';
                }
                if (medsam2StatusMsg) {
                    medsam2StatusMsg.style.color = '#fbbf24';
                    medsam2StatusMsg.textContent = 'Faites défiler les coupes ci-dessous et cliquez au centre de la lésion pour la segmenter en 3D.';
                }
            } else {
                if (tumorCutoutControlsBar) tumorCutoutControlsBar.style.display = 'none';
                if (vesselDrawModeBar) vesselDrawModeBar.style.display = 'block';
                if (mode === 'hepatic_artery') {
                    rvxActivePhase = 'arterial';
                    if (btnCtSeedArtery) btnCtSeedArtery.classList.add('active');
                } else if (mode === 'hepatic_vein') {
                    rvxActivePhase = 'venous';
                    if (btnCtSeedHv) btnCtSeedHv.classList.add('active');
                } else if (mode === 'liver_tumour') {
                    rvxActivePhase = 'portal';
                    if (btnCtTumor) btnCtTumor.classList.add('active');
                } else if (mode === 'all_vessels') {
                    // fallback neutre
                } else {
                    rvxActivePhase = 'portal';
                    if (btnCtSeedPv) btnCtSeedPv.classList.add('active');
                }
                if (prevMode !== mode) {
                    rvxManualSlices = {};
                    rvxActiveBrushStroke = null;
                    rvxActivePolyPoints = [];
                    updateManualVesselUI();
                }
                const cfg = RVX_CATEGORIES[mode] || RVX_CATEGORIES.all_vessels || RVX_CATEGORIES.portal_vein;
                const phaseLabel = rvxActivePhase === 'arterial' ? 'Phase Artérielle' : (rvxActivePhase === 'venous' ? 'Phase Tardive' : 'Phase Portale');
                const subLabel = rvxDrawSubMode === 'eraser' ? 'Gomme' : (rvxDrawSubMode === 'brush' ? 'Pinceau Manuel' : (rvxDrawSubMode === 'polygon' ? 'Contour Manuel' : 'Graine Auto'));
                if (badge) {
                    badge.textContent = rvxDrawSubMode === 'eraser'
                        ? `🧹 Gomme (${cfg.name}) • ${phaseLabel}`
                        : `📍 ${cfg.name} (${subLabel}) • ${phaseLabel}`;
                    badge.style.color = rvxDrawSubMode === 'eraser' ? '#f87171' : cfg.color;
                    badge.style.borderColor = rvxDrawSubMode === 'eraser' ? '#f87171' : cfg.color;
                }
                if (medsam2StatusMsg) {
                    medsam2StatusMsg.style.color = rvxDrawSubMode === 'eraser' ? '#fca5a5' : cfg.color;
                    if (rvxDrawSubMode === 'eraser') {
                        medsam2StatusMsg.textContent = `🧹 Gomme (${cfg.name}) : maintenez le clic gauche et passez sur la zone à retirer — l’effacement en 3D est immédiat au relâchement.`;
                    } else if (rvxDrawSubMode === 'brush') {
                        medsam2StatusMsg.textContent = `Pinceau ${cfg.name} (${phaseLabel}) : maintenez le clic gauche pour colorer le vaisseau sur une ou plusieurs coupes, puis cliquez sur « ✅ Valider Dessin & Afficher en 3D ».`;
                    } else if (rvxDrawSubMode === 'polygon') {
                        medsam2StatusMsg.textContent = `Contour ${cfg.name} (${phaseLabel}) : entourez le vaisseau à la main (double-clic pour fermer), puis cliquez sur « ✅ Valider Dessin & Afficher en 3D ».`;
                    } else {
                        medsam2StatusMsg.textContent = `Coupe affichée : ${phaseLabel}. Cliquez sur le vaisseau pour placer une graine « ${cfg.name} », ou utilisez « 🖌️ Pinceau » / « 🧹 Gomme ».`;
                    }
                }
            }
            if (currentJobId) {
                loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            }
            document.querySelectorAll('.rvx-phase-btn').forEach(b => {
                b.classList.toggle('active', b.getAttribute('data-phase') === rvxActivePhase);
            });
        }

        function setTab4ActiveSubtab(subtabId) {
            const subBtns = document.querySelectorAll('.tab4-subtab-btn');
            subBtns.forEach(btn => {
                const isMatch = btn.getAttribute('data-tab4-subtab') === subtabId;
                btn.classList.toggle('active', isMatch);
                btn.classList.toggle('btn-secondary', !isMatch);
            });

            const mainStudioGrid = document.getElementById('tab4MainStudioGrid');
            const paneEngines = document.getElementById('tab4SubpaneEngines');
            const paneCtLasso = document.getElementById('tab4SubpaneCtLasso');
            const paneTerritories = document.getElementById('tab3AdvancedLiverDashboard');
            const paneExports = document.getElementById('tab4SubpaneExports');

            if (subtabId === 'engines') {
                if (mainStudioGrid) {
                    mainStudioGrid.style.display = '';
                    mainStudioGrid.style.gridTemplateColumns = '';
                }
                if (paneEngines) paneEngines.style.display = 'block';
                if (paneCtLasso) paneCtLasso.style.display = 'none';
                if (paneTerritories) paneTerritories.style.display = 'none';
                if (paneExports) paneExports.style.display = 'none';
                setTimeout(() => window.dispatchEvent(new Event('resize')), 40);
            } else if (subtabId === 'ct-lasso') {
                if (mainStudioGrid) {
                    mainStudioGrid.style.display = '';
                    mainStudioGrid.style.gridTemplateColumns = window.innerWidth > 1100 ? 'minmax(560px, 1.08fr) 1fr' : '1fr';
                }
                if (paneEngines) paneEngines.style.display = 'none';
                if (paneCtLasso) paneCtLasso.style.display = 'block';
                if (paneTerritories) paneTerritories.style.display = 'none';
                if (paneExports) paneExports.style.display = 'none';
                if (!['tumor_cutout_lasso', 'medsam2_tumor', 'hepatic_artery', 'portal_vein', 'hepatic_vein'].includes(rvxActiveCategory)) {
                    setCtToolMode('tumor_cutout_lasso');
                } else {
                    setCtToolMode(rvxActiveCategory);
                }
                setTimeout(() => window.dispatchEvent(new Event('resize')), 40);
            } else if (subtabId === 'territories') {
                if (mainStudioGrid) mainStudioGrid.style.display = 'none';
                if (paneTerritories) paneTerritories.style.display = 'grid';
                if (paneExports) paneExports.style.display = 'none';
            } else if (subtabId === 'exports') {
                if (mainStudioGrid) mainStudioGrid.style.display = 'none';
                if (paneTerritories) paneTerritories.style.display = 'none';
                if (paneExports) paneExports.style.display = 'block';
            }
        }

        document.querySelectorAll('.tab4-subtab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const target = btn.getAttribute('data-tab4-subtab');
                if (target) setTab4ActiveSubtab(target);
            });
        });

        if (btnJumpToCtLasso) {
            btnJumpToCtLasso.onclick = () => {
                rvxActiveCategory = 'tumor_cutout_lasso';
                setTab4ActiveSubtab('ct-lasso');
            };
        }

        // Activer par défaut le sous-onglet Coupe CT, Lasso Tumoral & Graines
        setTab4ActiveSubtab('ct-lasso');

        if (tumorCutoutHalfDepth && tumorCutoutHalfDepthLbl) {
            tumorCutoutHalfDepth.oninput = () => {
                const v = parseInt(tumorCutoutHalfDepth.value, 10) || 0;
                tumorCutoutHalfDepthLbl.textContent = v === 0 ? 'Auto (3D)' : `±${v} coupes`;
            };
        }

        if (btnClearTumorLasso) {
            btnClearTumorLasso.onclick = () => {
                tumorLassoPoints = [];
                tumorLassoSlices = {};
                if (typeof updateTumorLassoSlicesBadge === 'function') updateTumorLassoSlicesBadge();
                drawRvxSliceCanvas();
            };
        }
        const btnFloatingClearLasso = document.getElementById('btnFloatingClearLasso');
        if (btnFloatingClearLasso) {
            btnFloatingClearLasso.onclick = () => {
                tumorLassoPoints = [];
                delete tumorLassoSlices[rvxCurrentSliceZ];
                if (typeof updateTumorLassoSlicesBadge === 'function') updateTumorLassoSlicesBadge();
                drawRvxSliceCanvas();
            };
        }
        const btnFloatingApplyCutout = document.getElementById('btnFloatingApplyCutout');
        if (btnFloatingApplyCutout && btnApplyTumorCutout) {
            btnFloatingApplyCutout.onclick = () => btnApplyTumorCutout.click();
        }
        window.addEventListener('keydown', (ev) => {
            if (rvxActiveCategory !== 'tumor_cutout_lasso') return;
            if (ev.key === 'Enter' && tumorLassoPoints && tumorLassoPoints.length >= 3 && btnApplyTumorCutout && !btnApplyTumorCutout.disabled) {
                ev.preventDefault();
                btnApplyTumorCutout.click();
            } else if (ev.key === 'Escape' && tumorLassoPoints && tumorLassoPoints.length > 0) {
                tumorLassoPoints = [];
                drawRvxSliceCanvas();
            }
        });

        if (btnTumorLasso) {
            btnTumorLasso.onclick = () => {
                tumorLassoPoints = [];
                setCtToolMode('tumor_cutout_lasso');
            };
        }

        if (btnMedSAM2) {
            btnMedSAM2.onclick = () => {
                setCtToolMode('medsam2_tumor');
            };
        }

        if (btnCtSeedArtery) btnCtSeedArtery.onclick = () => setCtToolMode('hepatic_artery');
        if (btnCtSeedPv) btnCtSeedPv.onclick = () => setCtToolMode('portal_vein');
        if (btnCtSeedHv) btnCtSeedHv.onclick = () => setCtToolMode('hepatic_vein');
        if (btnCtTumor) {
            btnCtTumor.onclick = () => {
                if (rvxDrawSubMode === 'seed') {
                    rvxDrawSubMode = 'eraser';
                    document.querySelectorAll('.vessel-draw-mode-btn').forEach(b => {
                        b.classList.toggle('active', b.getAttribute('data-draw-mode') === 'eraser');
                    });
                }
                setCtToolMode('liver_tumour');
                updateManualVesselUI();
            };
        }

        if (btnApplyTumorCutout) {
            btnApplyTumorCutout.onclick = async () => {
                if (!currentJobId) return;
                if (tumorLassoPoints && tumorLassoPoints.length >= 3) {
                    tumorLassoSlices[rvxCurrentSliceZ] = tumorLassoPoints.slice();
                }
                const slicesList = Object.entries(tumorLassoSlices)
                    .map(([zKey, pts]) => ({
                        z: parseInt(zKey, 10),
                        polygon: (pts || []).map(p => [p.x, p.y])
                    }))
                    .filter(s => s.polygon.length >= 3);

                if (slicesList.length === 0) {
                    if (medsam2StatusMsg) {
                        medsam2StatusMsg.style.color = '#f87171';
                        medsam2StatusMsg.textContent = '⚠️ Tracez d’abord 1 à 4+ contours autour de la tumeur sur les coupes CT.';
                    }
                    return;
                }
                const halfDepthVal = tumorCutoutHalfDepth ? (parseInt(tumorCutoutHalfDepth.value, 10) || 0) : 0;
                btnApplyTumorCutout.disabled = true;
                if (medsam2StatusMsg) {
                    medsam2StatusMsg.style.color = '#38bdf8';
                    medsam2StatusMsg.textContent = slicesList.length >= 2
                        ? `⏳ Reconstruction 3D de la tumeur par interpolation entre ${slicesList.length} contours...`
                        : `⏳ Découpage 3D de la tumeur (coupe Z=${slicesList[0].z}) et soustraction des vaisseaux...`;
                }
                try {
                    const useMulti = slicesList.length >= 2;
                    const endpoint = useMulti
                        ? `/api/job/${currentJobId}/cutout-tumor-multi-polygon`
                        : `/api/job/${currentJobId}/cutout-tumor-polygon`;
                    const bodyObj = useMulti
                        ? {
                            slices: slicesList,
                            safety_margin_voxels: 2,
                            phase: rvxActivePhase || 'portal',
                            append_existing: true
                        }
                        : {
                            z_idx: slicesList[0].z,
                            polygon_px: slicesList[0].polygon,
                            half_depth_slices: halfDepthVal > 0 ? halfDepthVal : null,
                            cutout_mode: 'ellipsoid',
                            safety_margin_voxels: 2,
                            phase: rvxActivePhase || 'portal',
                            append_existing: true
                        };
                    const res = await fetch(endpoint, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(bodyObj)
                    });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec du découpage tumoral 3D");
                    const rem = d.tumor?.vessel_triangles_removed ?? 0;
                    if (medsam2StatusMsg) {
                        medsam2StatusMsg.style.color = '#34d399';
                        medsam2StatusMsg.textContent = `✅ Tumeur reconstruite (${slicesList.length} contour(s)) : ${d.tumor?.volume_ml ?? 0} mL (${d.tumor?.slices_spanned ?? 1} coupes) — ${rem} facettes retirées des vaisseaux !`;
                    }
                    tumorLassoPoints = [];
                    tumorLassoSlices = {};
                    if (typeof updateTumorLassoSlicesBadge === 'function') updateTumorLassoSlicesBadge();
                    drawRvxSliceCanvas();
                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] });
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    if (medsam2StatusMsg) {
                        medsam2StatusMsg.style.color = '#f87171';
                        medsam2StatusMsg.textContent = `❌ ${err.message}`;
                    }
                } finally {
                    btnApplyTumorCutout.disabled = false;
                }
            };
        }

        if (btnResetTumorCutout) {
            btnResetTumorCutout.onclick = async () => {
                if (!currentJobId) return;
                if (medsam2StatusMsg) {
                    medsam2StatusMsg.style.color = '#38bdf8';
                    medsam2StatusMsg.textContent = '⏳ Restauration des maillages vasculaires d’origine...';
                }
                try {
                    const res = await fetch(`/api/job/${currentJobId}/reset-tumor-cutout`, { method: 'POST' });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec restauration");
                    tumorLassoPoints = [];
                    drawRvxSliceCanvas();
                    if (medsam2StatusMsg) {
                        medsam2StatusMsg.style.color = '#34d399';
                        medsam2StatusMsg.textContent = '✅ Découpages annulés et vaisseaux d’origine restaurés.';
                    }
                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] });
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    if (medsam2StatusMsg) {
                        medsam2StatusMsg.style.color = '#f87171';
                        medsam2StatusMsg.textContent = `❌ ${err.message}`;
                    }
                }
            };
        }

        // Bouton d'installation / synchronisation des poids OpenPVHV (Zenodo)
        const btnInstallOpenPVHV = document.getElementById('btnInstallOpenPVHVWeights');
        const openpvhvStatusMsg = document.getElementById('openpvhvStatusMsg');
        if (btnInstallOpenPVHV) {
            btnInstallOpenPVHV.onclick = async () => {
                btnInstallOpenPVHV.disabled = true;
                btnInstallOpenPVHV.innerHTML = `<span>⏳</span> Vérification Zenodo / Dossier local...`;
                if (openpvhvStatusMsg) {
                    openpvhvStatusMsg.style.color = '#38bdf8';
                    openpvhvStatusMsg.textContent = 'Connexion à Zenodo (10.5281/zenodo.23619753) et vérification de models/openpvhv/...';
                }
                try {
                    const res = await fetch('/api/openpvhv/install-weights', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({})
                    });
                    const d = await res.json();
                    if (openpvhvStatusMsg) {
                        openpvhvStatusMsg.style.color = d.installed ? '#34d399' : '#fbbf24';
                        openpvhvStatusMsg.textContent = d.message || 'Vérification terminée.';
                    }
                    await refreshOpenPVHVStatus();
                } catch (err) {
                    if (openpvhvStatusMsg) {
                        openpvhvStatusMsg.style.color = '#f87171';
                        openpvhvStatusMsg.textContent = `Erreur : ${err.message}`;
                    }
                } finally {
                    btnInstallOpenPVHV.disabled = false;
                    btnInstallOpenPVHV.innerHTML = `<span>📥</span> Vérifier / Synchroniser Poids OpenPVHV (Zenodo / nnU-Net v2)`;
                }
            };
        }

        // Passerelle 3D Slicer Segment Editor (Mode Graphique)
        const btnOpenInSlicer = document.getElementById('tab3BtnOpenInSlicer');
        const btnReloadFromSlicer = document.getElementById('tab3BtnReloadFromSlicer');
        const bridgeStatus = document.getElementById('tab3SlicerBridgeStatus');

        if (btnOpenInSlicer) {
            btnOpenInSlicer.onclick = async () => {
                if (!currentJobId) {
                    alert("Aucune analyse en cours. Veuillez charger ou lancer une analyse d'abord.");
                    return;
                }
                btnOpenInSlicer.disabled = true;
                btnOpenInSlicer.innerHTML = `<span>⏳</span> Préparation et ouverture...`;
                if (bridgeStatus) {
                    bridgeStatus.style.color = '#c084fc';
                    bridgeStatus.textContent = "Conversion du scanner en NRRD et ouverture de 3D Slicer...";
                }
                try {
                    const res = await fetch(`/api/job/${currentJobId}/open-in-slicer-segment-editor`, {
                        method: 'POST'
                    });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec d'ouverture de 3D Slicer");

                    if (bridgeStatus) {
                        bridgeStatus.style.color = '#34d399';
                        bridgeStatus.textContent = "✅ 3D Slicer est ouvert avec le scanner et Segment Editor actif ! Effectuez vos retouches, puis cliquez sur 'Réimporter STL'.";
                    }
                } catch (err) {
                    if (bridgeStatus) {
                        bridgeStatus.style.color = '#f87171';
                        bridgeStatus.textContent = `❌ ${err.message}`;
                    }
                } finally {
                    btnOpenInSlicer.disabled = false;
                    btnOpenInSlicer.innerHTML = `<span>🚀</span> Ouvrir dans 3D Slicer`;
                }
            };
        }

        if (btnReloadFromSlicer) {
            btnReloadFromSlicer.onclick = async () => {
                if (!currentJobId) return;
                btnReloadFromSlicer.disabled = true;
                btnReloadFromSlicer.innerHTML = `<span>⏳</span> Réimportation...`;
                try {
                    const res = await fetch(`/api/job/${currentJobId}/reload-slicer-models`, {
                        method: 'POST'
                    });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec de réimportation");

                    if (bridgeStatus) {
                        bridgeStatus.style.color = '#34d399';
                        const reloadedNames = d.reloaded && d.reloaded.length ? d.reloaded.join(', ') : 'Modèles synchronisés';
                        bridgeStatus.textContent = `✅ Modèles actualisés : ${reloadedNames}`;
                        setTimeout(() => { if (bridgeStatus) bridgeStatus.textContent = ''; }, 4500);
                    }

                    // Recharger le visualiseur Tab 3
                    const updatedModelInfo = {
                        has_vessels: true,
                        vessels: d.vessels || []
                    };
                    await loadTab3VesselsMeshes(currentJobId, updatedModelInfo);

                    if (typeof load3DModel === 'function') {
                        load3DModel(currentJobId).catch(() => {});
                    }
                } catch (err) {
                    if (bridgeStatus) {
                        bridgeStatus.style.color = '#f87171';
                        bridgeStatus.textContent = `❌ ${err.message}`;
                    }
                } finally {
                    btnReloadFromSlicer.disabled = false;
                    btnReloadFromSlicer.innerHTML = `<span>📥</span> Réimporter STL`;
                }
            };
        }

        // Sliders Segment Editor
        const seSliderHuMin = document.getElementById('seSliderHuMin');
        const seLblHuMin = document.getElementById('seLblHuMin');
        const seSliderHuMax = document.getElementById('seSliderHuMax');
        const seLblHuMax = document.getElementById('seLblHuMax');
        const seSliderSmooth = document.getElementById('seSliderSmooth');
        const seLblSmooth = document.getElementById('seLblSmooth');

        if (seSliderHuMin && seLblHuMin) {
            seSliderHuMin.oninput = (e) => { seLblHuMin.textContent = `${e.target.value} HU`; };
        }
        if (seSliderHuMax && seLblHuMax) {
            seSliderHuMax.oninput = (e) => { seLblHuMax.textContent = `${e.target.value} HU`; };
        }
        if (seSliderSmooth && seLblSmooth) {
            seSliderSmooth.oninput = (e) => { seLblSmooth.textContent = `${parseFloat(e.target.value).toFixed(1)} mm`; };
        }

        // Presets Segment Editor
        document.querySelectorAll('.se-preset-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const minHu = btn.getAttribute('data-min');
                const maxHu = btn.getAttribute('data-max');
                if (seSliderHuMin && minHu) {
                    seSliderHuMin.value = minHu;
                    if (seLblHuMin) seLblHuMin.textContent = `${minHu} HU`;
                }
                if (seSliderHuMax && maxHu) {
                    seSliderHuMax.value = maxHu;
                    if (seLblHuMax) seLblHuMax.textContent = `${maxHu} HU`;
                }
            });
        });

        // Sous-onglets R-Vessel-X
        const rvxBtnPv = document.getElementById('rvxSubtabBtnPv');
        const rvxBtnIvc = document.getElementById('rvxSubtabBtnIvc');
        const rvxBtnParenchyma = document.getElementById('rvxSubtabBtnParenchyma');
        const rvxContentPv = document.getElementById('rvxContentPv');
        const rvxContentIvc = document.getElementById('rvxContentIvc');
        const rvxContentParenchyma = document.getElementById('rvxContentParenchyma');

        function switchRvxSubtab(activeBtn, activeContent) {
            [rvxBtnPv, rvxBtnIvc, rvxBtnParenchyma].forEach(b => {
                if (b) {
                    b.classList.remove('active');
                    b.classList.add('btn-secondary');
                }
            });
            [rvxContentPv, rvxContentIvc, rvxContentParenchyma].forEach(c => {
                if (c) c.style.display = 'none';
            });
            if (activeBtn) {
                activeBtn.classList.add('active');
                activeBtn.classList.remove('btn-secondary');
            }
            if (activeContent) {
                activeContent.style.display = 'block';
            }
        }

        if (rvxBtnPv) {
            rvxBtnPv.onclick = () => {
                switchRvxSubtab(rvxBtnPv, rvxContentPv);
                setRvxActiveCategory('portal_vein');
            };
        }
        if (rvxBtnIvc) {
            rvxBtnIvc.onclick = () => {
                switchRvxSubtab(rvxBtnIvc, rvxContentIvc);
                setRvxActiveCategory('inferior_vena_cava');
            };
        }
        if (rvxBtnParenchyma) {
            rvxBtnParenchyma.onclick = () => {
                switchRvxSubtab(rvxBtnParenchyma, rvxContentParenchyma);
                setRvxActiveCategory('parenchyma');
            };
        }

        // Curseur de profondeur d'arbre de nœuds R-Vessel-X
        const rvxSliderDepth = document.getElementById('rvxSliderDepth');
        const rvxLblDepth = document.getElementById('rvxLblDepth');
        if (rvxSliderDepth && rvxLblDepth) {
            const depthLabels = {
                '1': 'Ordre 1 (Tronc hilaire)',
                '2': 'Ordre 2 (Branches D / G)',
                '3': 'Ordre 3 (Segmentaire)',
                '4': 'Ordre 4 (Sous-segmentaire)'
            };
            rvxSliderDepth.oninput = (e) => {
                rvxLblDepth.textContent = depthLabels[e.target.value] || `Ordre ${e.target.value}`;
            };
        }

        const sliderHuMin = document.getElementById('tab3SliderHuMin');
        const lblHuMin = document.getElementById('tab3LblHuMin');
        const sliderHuMax = document.getElementById('tab3SliderHuMax');
        const lblHuMax = document.getElementById('tab3LblHuMax');
        const sliderSplit = document.getElementById('tab3SliderSplitRatio');
        const lblSplit = document.getElementById('tab3LblSplitRatio');
        const chkIvc = document.getElementById('tab3ChkIvc');
        const btnRecalc = document.getElementById('tab3BtnRecalculate');
        const statusEl = document.getElementById('tab3RecalculateStatus');

        if (sliderHuMin && lblHuMin) {
            sliderHuMin.oninput = (e) => { lblHuMin.textContent = `${e.target.value} HU`; };
        }
        if (sliderHuMax && lblHuMax) {
            sliderHuMax.oninput = (e) => { lblHuMax.textContent = `${e.target.value} HU`; };
        }
        if (sliderSplit && lblSplit) {
            sliderSplit.oninput = (e) => { lblSplit.textContent = `${e.target.value}%`; };
        }

        // Presets cliniques TotalSeg
        document.querySelectorAll('.tab3-preset-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const minHu = btn.getAttribute('data-min-hu');
                const maxHu = btn.getAttribute('data-max-hu');
                const split = btn.getAttribute('data-split');

                if (sliderHuMin && minHu) {
                    sliderHuMin.value = minHu;
                    if (lblHuMin) lblHuMin.textContent = `${minHu} HU`;
                }
                if (sliderHuMax && maxHu) {
                    sliderHuMax.value = maxHu;
                    if (lblHuMax) lblHuMax.textContent = `${maxHu} HU`;
                }
                if (sliderSplit && split) {
                    sliderSplit.value = split;
                    if (lblSplit) lblSplit.textContent = `${split}%`;
                }
            });
        });

        // Bouton de Recalcul immédiat
        if (btnRecalc) {
            btnRecalc.onclick = async () => {
                if (!currentJobId) {
                    alert("Aucune analyse en cours. Veuillez charger ou lancer une analyse d'abord.");
                    return;
                }

                let huMin = sliderHuMin ? parseFloat(sliderHuMin.value) : 100;
                let huMax = sliderHuMax ? parseFloat(sliderHuMax.value) : 400;
                const splitRatio = sliderSplit ? (parseFloat(sliderSplit.value) / 100.0) : 0.58;
                const extractIvc = tab3ActiveEngine === 'rvesselx'
                    ? (document.getElementById('rvxChkIvc')?.checked ?? true)
                    : (chkIvc ? chkIvc.checked : true);

                const filterType = document.querySelector('input[name="rvxFilterSelect"]:checked')?.value || 'frangi';
                const vmtkSmoothing = document.getElementById('rvxChkVmtk')?.checked ?? true;
                const bifurcationDepth = parseInt(document.getElementById('rvxSliderDepth')?.value || 3);
                const seSmooth = parseFloat(document.getElementById('seSliderSmooth')?.value || 1.0);

                if (tab3ActiveEngine === 'segment_editor') {
                    huMin = parseFloat(document.getElementById('seSliderHuMin')?.value || 110);
                    huMax = parseFloat(document.getElementById('seSliderHuMax')?.value || 400);
                }

                const totalSeedsCount = ((rvxSeeds.hepatic_artery?.length || 0) + (rvxSeeds.portal_vein?.length || 0) + (rvxSeeds.hepatic_vein?.length || 0));
                btnRecalc.disabled = true;

                let loadingMsg = 'Recalcul des maillages en cours...';
                let statusDetail = 'Extraction et découpe géométrique des veines par IA...';
                const scissureWeight = parseFloat(document.getElementById('openpvhvSliderScissure')?.value || 1.0);
                const modelVariant = document.getElementById('openpvhvSelectVariant')?.value || 'openpvhv';
                const crossingAngle = parseFloat(document.getElementById('gccnSliderCrossingAngle')?.value || 55.0);

                if (tab3ActiveEngine === 'openpvhv') {
                    const variantNames = {
                        openpvhv: 'OpenPVHV / HVM',
                        gccn_livs: '3D-GCCN / LiVS',
                        livermask: 'livermask',
                        ensemble_pvhv: 'Consensus Multi-Modèles'
                    };
                    loadingMsg = `Reconstruction ${variantNames[modelVariant] || 'OpenPVHV'} en cours...`;
                    statusDetail = `Séparation 3D (${variantNames[modelVariant] || 'OpenPVHV'} — Scissures ${scissureWeight.toFixed(1)}x, Angle GCCN ${crossingAngle}°)...`;
                } else if (tab3ActiveEngine === 'rvesselx') {
                    loadingMsg = 'Reconstruction R-Vessel-X en cours...';
                    statusDetail = `Extraction SlicerRVXLiverSegmentation (${filterType.toUpperCase()} + VMTK${totalSeedsCount > 0 ? ` + ${totalSeedsCount} Graines Guidées` : ''})...`;
                } else if (tab3ActiveEngine === 'segment_editor') {
                    loadingMsg = 'Segmentation Segment Editor en cours...';
                    statusDetail = `Pipeline Segment Editor (Seuillage ${huMin}-${huMax} HU + Îlots de graines + Lissage ${seSmooth}mm)...`;
                }

                btnRecalc.innerHTML = `<span>⏳</span> ${loadingMsg}`;
                if (statusEl) {
                    statusEl.style.color = '#38bdf8';
                    statusEl.textContent = statusDetail;
                }

                try {
                    const endpoint = tab3ActiveEngine === 'openpvhv'
                        ? `/api/job/${currentJobId}/openpvhv-resegment`
                        : `/api/job/${currentJobId}/resegment-vessels`;

                    const payload = tab3ActiveEngine === 'openpvhv'
                        ? {
                            vessel_min_hu: huMin,
                            vessel_max_hu: huMax,
                            scissure_weight: scissureWeight,
                            vmtk_smoothing: true,
                            model_variant: modelVariant,
                            crossing_angle_deg: crossingAngle
                        }
                        : {
                            vessel_min_hu: huMin,
                            vessel_max_hu: huMax,
                            split_ratio: splitRatio,
                            extract_ivc: extractIvc,
                            vascular_engine: tab3ActiveEngine,
                            vesselness_filter: filterType,
                            vmtk_smoothing: vmtkSmoothing,
                            bifurcation_depth: bifurcationDepth,
                            scale_range: [1.2, 2.5, 4.5],
                            segment_editor_smoothing: seSmooth,
                            seeds: (tab3ActiveEngine === 'rvesselx' || tab3ActiveEngine === 'segment_editor') ? rvxSeeds : null
                        };

                    const res = await fetch(endpoint, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload)
                    });

                    if (!res.ok) {
                        const errData = await res.json().catch(() => ({}));
                        throw new Error(errData.detail || "Échec du recalcul vasculaire");
                    }

                    const data = await res.json();
                    if (statusEl) {
                        statusEl.style.color = '#34d399';
                        let engineLabel = 'TotalSegmentator';
                        if (tab3ActiveEngine === 'openpvhv') {
                            engineLabel = data.method || 'OpenPVHV / HVM (nnU-Net v2 + Couinaud)';
                        } else if (tab3ActiveEngine === 'rvesselx') {
                            engineLabel = `SlicerRVXLiverSegmentation (${filterType.toUpperCase()})`;
                        } else if (tab3ActiveEngine === 'segment_editor') {
                            engineLabel = 'Segment Editor (Threshold + Islands)';
                        }
                        statusEl.textContent = `✅ ${engineLabel} : Maillages actualisés avec succès (${data.elapsed_seconds || '0.8'}s) !`;
                        setTimeout(() => { if (statusEl) statusEl.textContent = ''; }, 4500);
                    }

                    // Mettre à jour l'indicateur KPI d'algorithme
                    const kpiMethodEl = document.getElementById('kpiVesselMethod');
                    if (kpiMethodEl) {
                        if (tab3ActiveEngine === 'openpvhv') {
                            kpiMethodEl.textContent = data.method || 'OpenPVHV / HVM (nnU-Net v2)';
                        } else if (tab3ActiveEngine === 'rvesselx') {
                            kpiMethodEl.textContent = `R-Vessel-X (${filterType === 'frangi' ? 'Frangi' : 'Sato'} + VMTK)`;
                        } else if (tab3ActiveEngine === 'segment_editor') {
                            kpiMethodEl.textContent = 'Segment Editor (Threshold + Islands)';
                        } else {
                            kpiMethodEl.textContent = 'TotalSegmentator IA';
                        }
                    }

                    // Actualiser le visualiseur Tab 3
                    const updatedModelInfo = {
                        has_vessels: true,
                        vessels: data.vessels || []
                    };
                    await loadTab3VesselsMeshes(currentJobId, updatedModelInfo);
                    if (data.openpvhv && data.openpvhv.advanced_liver_analysis) {
                        renderAdvancedLiverDashboard(data.openpvhv.advanced_liver_analysis);
                    }

                    // Mettre également à jour le visualiseur de l'onglet 2 si instancié
                    if (typeof load3DModel === 'function') {
                        load3DModel(currentJobId).catch(() => {});
                    }
                } catch (err) {
                    console.error("Erreur recalcul vaisseaux :", err);
                    if (statusEl) {
                        statusEl.style.color = '#ef4444';
                        statusEl.textContent = `❌ Erreur : ${err.message}`;
                    }
                    alert("Impossible de recalculer les vaisseaux : " + err.message);
                } finally {
                    btnRecalc.disabled = false;
                    let finalLabel = 'Recalculer les Maillages 3D Immédiatement';
                    if (tab3ActiveEngine === 'openpvhv') {
                        finalLabel = 'Reconstruire avec OpenPVHV / HVM (Séparation Porte / VSH)';
                    } else if (tab3ActiveEngine === 'rvesselx') {
                        finalLabel = 'Reconstruire avec SlicerRVXLiverSegmentation (R-Vessel-X)';
                    } else if (tab3ActiveEngine === 'segment_editor') {
                        finalLabel = 'Reconstruire avec Segment Editor (HU + Îlots)';
                    }
                    btnRecalc.innerHTML = `<span id="tab3BtnRecalcText">⚡ ${finalLabel}</span>`;
                }
            };
        }

        // Fonction réutilisable pour effacer toute la reconstruction vasculaire
        // (permet de tester les moteurs IA successivement ou de repartir "From scratch" dans le sous-onglet 2)
        async function clearJobVesselsReconstruction(triggerBtn, feedbackEl) {
            if (!currentJobId) {
                alert("Aucune analyse en cours. Veuillez charger ou lancer une analyse d'abord.");
                return;
            }
            const origHtml = triggerBtn ? triggerBtn.innerHTML : '';
            if (triggerBtn) {
                triggerBtn.disabled = true;
                triggerBtn.innerHTML = '<span>⏳</span> <span>Effacement en cours...</span>';
            }
            if (feedbackEl) {
                feedbackEl.style.color = '#fbbf24';
                feedbackEl.textContent = 'Suppression des maillages vasculaires précédents...';
            }
            try {
                const res = await fetch(`/api/job/${currentJobId}/clear-vessels`, { method: 'POST' });
                if (!res.ok) {
                    const errData = await res.json().catch(() => ({}));
                    throw new Error(errData.detail || "Échec de l'effacement vasculaire");
                }
                const data = await res.json();

                // Réinitialiser les graines et dessins manuels locaux
                if (typeof rvxSeeds === 'object' && rvxSeeds) {
                    rvxSeeds.hepatic_artery = [];
                    rvxSeeds.portal_vein = [];
                    rvxSeeds.hepatic_vein = [];
                }
                if (typeof manualVesselStrokes === 'object' && manualVesselStrokes) {
                    manualVesselStrokes.arterial = [];
                    manualVesselStrokes.portal = [];
                    manualVesselStrokes.venous = [];
                }
                if (typeof renderRvxSeedsOverlay === 'function') {
                    try { renderRvxSeedsOverlay(); } catch (_) {}
                }
                if (typeof updateManualVesselCountUi === 'function') {
                    try { updateManualVesselCountUi(); } catch (_) {}
                }

                if (currentAnalysisResult && currentAnalysisResult.model_3d) {
                    currentAnalysisResult.model_3d.has_vessels = false;
                    currentAnalysisResult.model_3d.vessels = data.vessels || [];
                }

                const kpiMethodEl = document.getElementById('kpiVesselMethod');
                if (kpiMethodEl) {
                    kpiMethodEl.textContent = 'Aucune (Prêt pour reconstruction ou From scratch)';
                }

                await loadTab3VesselsMeshes(currentJobId, {
                    has_vessels: false,
                    vessels: data.vessels || []
                });

                if (typeof load3DModel === 'function') {
                    load3DModel(currentJobId).catch(() => {});
                }

                if (feedbackEl) {
                    feedbackEl.style.color = '#34d399';
                    feedbackEl.textContent = '🗑️ Reconstruction vasculaire effacée. Testez un moteur ou dessinez « From scratch » dans le sous-onglet 2.';
                    setTimeout(() => { if (feedbackEl) feedbackEl.textContent = ''; }, 5000);
                }
            } catch (err) {
                console.error("Erreur effacement vaisseaux :", err);
                if (feedbackEl) {
                    feedbackEl.style.color = '#ef4444';
                    feedbackEl.textContent = `❌ Erreur : ${err.message}`;
                }
                alert("Impossible d'effacer la reconstruction vasculaire : " + err.message);
            } finally {
                if (triggerBtn) {
                    triggerBtn.disabled = false;
                    triggerBtn.innerHTML = origHtml;
                }
            }
        }

        const btnClearVesselsSub1 = document.getElementById('tab3BtnClearVessels');
        if (btnClearVesselsSub1) {
            btnClearVesselsSub1.onclick = () => clearJobVesselsReconstruction(btnClearVesselsSub1, statusEl);
        }
        const btnClearVesselsSub2 = document.getElementById('tab4Sub2BtnClearVessels');
        if (btnClearVesselsSub2) {
            const ctFeedbackEl = document.getElementById('tumorCutoutStatus');
            btnClearVesselsSub2.onclick = () => clearJobVesselsReconstruction(btnClearVesselsSub2, ctFeedbackEl || statusEl);
        }

        const chkOverlay3D = document.getElementById('chkOverlay3DOnSlice');
        if (chkOverlay3D) {
            chkOverlay3D.onchange = () => refreshRvx3DOverlay();
        }

        const btnValidateVessels = document.getElementById('tab4BtnValidateVessels');
        const validateStatusEl = document.getElementById('tab4ValidateVesselsStatus');
        if (btnValidateVessels) {
            btnValidateVessels.onclick = async () => {
                if (!currentJobId) {
                    alert("Aucune analyse en cours.");
                    return;
                }
                const origHtml = btnValidateVessels.innerHTML;
                btnValidateVessels.disabled = true;
                btnValidateVessels.innerHTML = '⏳ Validation...';
                try {
                    const res = await fetch(`/api/job/${currentJobId}/validate-vessels`, { method: 'POST' });
                    const data = await res.json();
                    if (!res.ok) throw new Error(data.detail || "Échec de la validation vasculaire");

                    if (validateStatusEl) {
                        validateStatusEl.style.display = 'block';
                        validateStatusEl.innerHTML = `🔒 <strong>Reconstruction vasculaire validée définitivement</strong> — vos renommages, découpes tumorales et retouches sont figés (${(data.vessels || []).length} structure(s)).`;
                    }
                    const kpiMethodEl = document.getElementById('kpiVesselMethod');
                    if (kpiMethodEl) {
                        kpiMethodEl.textContent = '🔒 Validée Définitivement';
                    }
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                    refreshRvx3DOverlay();
                } catch (err) {
                    alert("Erreur lors de la validation : " + err.message);
                } finally {
                    btnValidateVessels.disabled = false;
                    btnValidateVessels.innerHTML = origHtml;
                }
            };
        }

        // Plein Écran du Visualiseur 3D Haute Résolution (Onglet 4)
        const btnFullscreen3D = document.getElementById('tab3BtnFullscreen3D');
        const viewerCard3D = document.getElementById('tab3ViewerCard');
        const vessels3dContainer = document.getElementById('vessels3dContainer');
        if (btnFullscreen3D && viewerCard3D && vessels3dContainer) {
            let isCssFullscreen3D = false;

            const applyFullscreenLayout = (active) => {
                if (active) {
                    viewerCard3D.style.position = 'fixed';
                    viewerCard3D.style.inset = '0';
                    viewerCard3D.style.zIndex = '9999';
                    viewerCard3D.style.width = '100vw';
                    viewerCard3D.style.height = '100vh';
                    viewerCard3D.style.borderRadius = '0';
                    viewerCard3D.style.margin = '0';
                    viewerCard3D.style.overflow = 'auto';
                    viewerCard3D.style.background = '#090c12';
                    vessels3dContainer.style.height = 'calc(100vh - 190px)';
                    vessels3dContainer.style.minHeight = '480px';
                    btnFullscreen3D.innerHTML = '✕ Quitter Plein Écran';
                    btnFullscreen3D.style.borderColor = 'rgba(248, 113, 113, 0.7)';
                    btnFullscreen3D.style.color = '#fca5a5';
                } else {
                    viewerCard3D.style.position = '';
                    viewerCard3D.style.inset = '';
                    viewerCard3D.style.zIndex = '';
                    viewerCard3D.style.width = '';
                    viewerCard3D.style.height = '';
                    viewerCard3D.style.borderRadius = '';
                    viewerCard3D.style.margin = '';
                    viewerCard3D.style.overflow = '';
                    viewerCard3D.style.background = '';
                    vessels3dContainer.style.height = '540px';
                    vessels3dContainer.style.minHeight = '520px';
                    btnFullscreen3D.innerHTML = '⛶ Plein Écran';
                    btnFullscreen3D.style.borderColor = 'rgba(56, 189, 248, 0.6)';
                    btnFullscreen3D.style.color = '#38bdf8';
                }
                setTimeout(() => {
                    if (vesselsViewerInstance && typeof vesselsViewerInstance.resize === 'function') {
                        vesselsViewerInstance.resize();
                    }
                    window.dispatchEvent(new Event('resize'));
                }, 60);
            };

            btnFullscreen3D.onclick = async () => {
                const nativeFsEl = document.fullscreenElement || document.webkitFullscreenElement;
                if (nativeFsEl === viewerCard3D) {
                    if (document.exitFullscreen) await document.exitFullscreen().catch(() => {});
                    else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
                    isCssFullscreen3D = false;
                    applyFullscreenLayout(false);
                    return;
                }
                if (isCssFullscreen3D) {
                    isCssFullscreen3D = false;
                    applyFullscreenLayout(false);
                    return;
                }
                if (viewerCard3D.requestFullscreen) {
                    try {
                        await viewerCard3D.requestFullscreen();
                        applyFullscreenLayout(true);
                        return;
                    } catch (_) {}
                }
                isCssFullscreen3D = true;
                applyFullscreenLayout(true);
            };

            document.addEventListener('fullscreenchange', () => {
                const active = (document.fullscreenElement === viewerCard3D);
                if (!active && !isCssFullscreen3D) {
                    applyFullscreenLayout(false);
                } else if (active) {
                    applyFullscreenLayout(true);
                }
            });

            window.addEventListener('keydown', (ev) => {
                if (ev.key === 'Escape' && isCssFullscreen3D) {
                    isCssFullscreen3D = false;
                    applyFullscreenLayout(false);
                }
            });
        }

        // Plein Écran Coupe MPR & Projection MIP (Sous-onglet 2)
        const btnFullscreenMprMip = document.getElementById('btnFullscreenMprMip');
        const subpaneCtLasso = document.getElementById('tab4SubpaneCtLasso');
        const rvxSliceContainer = document.getElementById('rvxSliceContainer');
        if (btnFullscreenMprMip && subpaneCtLasso && rvxSliceContainer) {
            let isCssFullscreenMpr = false;

            const applyMprFullscreenLayout = (active) => {
                if (active) {
                    subpaneCtLasso.style.position = 'fixed';
                    subpaneCtLasso.style.inset = '0';
                    subpaneCtLasso.style.zIndex = '9999';
                    subpaneCtLasso.style.width = '100vw';
                    subpaneCtLasso.style.height = '100vh';
                    subpaneCtLasso.style.borderRadius = '0';
                    subpaneCtLasso.style.margin = '0';
                    subpaneCtLasso.style.overflowY = 'auto';
                    subpaneCtLasso.style.background = '#0b1120';
                    rvxSliceContainer.style.maxWidth = 'min(82vh, 92vw)';
                    rvxSliceContainer.style.margin = '0 auto';
                    btnFullscreenMprMip.innerHTML = '✕ Quitter Plein Écran';
                    btnFullscreenMprMip.style.borderColor = 'rgba(248, 113, 113, 0.7)';
                    btnFullscreenMprMip.style.color = '#fca5a5';
                } else {
                    subpaneCtLasso.style.position = '';
                    subpaneCtLasso.style.inset = '';
                    subpaneCtLasso.style.zIndex = '';
                    subpaneCtLasso.style.width = '';
                    subpaneCtLasso.style.height = '';
                    subpaneCtLasso.style.borderRadius = '';
                    subpaneCtLasso.style.margin = '';
                    subpaneCtLasso.style.overflowY = '';
                    subpaneCtLasso.style.background = '';
                    rvxSliceContainer.style.maxWidth = '';
                    rvxSliceContainer.style.margin = '';
                    btnFullscreenMprMip.innerHTML = '⛶ Plein Écran MPR/MIP';
                    btnFullscreenMprMip.style.borderColor = 'rgba(56, 189, 248, 0.6)';
                    btnFullscreenMprMip.style.color = '#38bdf8';
                }
                setTimeout(() => {
                    if (typeof drawRvxSliceCanvas === 'function') drawRvxSliceCanvas();
                }, 60);
            };

            btnFullscreenMprMip.onclick = async () => {
                const nativeFsEl = document.fullscreenElement || document.webkitFullscreenElement;
                if (nativeFsEl === subpaneCtLasso) {
                    if (document.exitFullscreen) await document.exitFullscreen().catch(() => {});
                    else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
                    isCssFullscreenMpr = false;
                    applyMprFullscreenLayout(false);
                    return;
                }
                if (isCssFullscreenMpr) {
                    isCssFullscreenMpr = false;
                    applyMprFullscreenLayout(false);
                    return;
                }
                if (subpaneCtLasso.requestFullscreen) {
                    try {
                        await subpaneCtLasso.requestFullscreen();
                        applyMprFullscreenLayout(true);
                        return;
                    } catch (_) {}
                }
                isCssFullscreenMpr = true;
                applyMprFullscreenLayout(true);
            };

            document.addEventListener('fullscreenchange', () => {
                const active = (document.fullscreenElement === subpaneCtLasso);
                if (!active && !isCssFullscreenMpr && subpaneCtLasso.style.position === 'fixed') {
                    applyMprFullscreenLayout(false);
                } else if (active) {
                    applyMprFullscreenLayout(true);
                }
            });

            window.addEventListener('keydown', (ev) => {
                if (ev.key === 'Escape' && isCssFullscreenMpr) {
                    isCssFullscreenMpr = false;
                    applyMprFullscreenLayout(false);
                }
            });
        }
    }

    // =========================================================================
    // VISIONNEUSE DE COUPE AXIALE CT & ANNOTATION D'ARBRE DE NŒUDS R-VESSEL-X
    // =========================================================================
    let rvxCurrentSliceZ = 18;
    let rvxMaxSliceZ = 35;
    let rvxActivePlane = 'axial'; // 'axial' | 'coronal' | 'sagittal'
    let rvxMipThicknessMm = 0;
    let rvxMprDims = { z: 567, y: 512, x: 512 };
    let rvxActiveCategory = 'portal_vein';
    let rvxActivePhase = 'portal'; // 'arterial' | 'portal' | 'venous'
    let rvxDrawSubMode = 'seed'; // 'seed' | 'brush' | 'polygon'
    let rvxBrushRadiusPx = 6;
    let rvxManualSlices = {}; // { [z]: { strokes: [{ points: [[x,y],...], radius }], polygons: [[[x,y],...]] } }
    let rvxActiveBrushStroke = null;
    let rvxActivePolyPoints = [];
    let isDrawingManualPoly = false;
    let rvxLastCursorVol = null;
    let rvxSeeds = {
        hepatic_artery: [],
        portal_vein: [],
        hepatic_vein: []
    };
    let rvxOrientation = {
        rotationDeg: 0,
        flipV: true,
        flipH: false
    };
    let rvxViewZoom = 1.0;
    let rvxViewPanX = 0.0;
    let rvxViewPanY = 0.0;
    let rvxPanModeActive = false;
    let isPanningRvxSlice = false;
    let rvxPanStartClient = { x: 0, y: 0 };
    let rvxPanStartOffset = { x: 0, y: 0 };
    let rvxWindowing = {
        ww: 400,
        wl: 40
    };
    let rvxActiveImage = null;
    let rvxOverlay3DImage = null;
    let rvxOverlay3DEnabled = true;
    let rvxOverlay3DReqSeq = 0;

    function refreshRvx3DOverlay(jobId = currentJobId, z = rvxCurrentSliceZ) {
        const chk = document.getElementById('chkOverlay3DOnSlice');
        rvxOverlay3DEnabled = chk ? chk.checked : true;
        if (!rvxOverlay3DEnabled || !jobId) {
            rvxOverlay3DImage = null;
            if (typeof drawRvxSliceCanvas === 'function') drawRvxSliceCanvas();
            return;
        }
        const seq = ++rvxOverlay3DReqSeq;
        const oImg = new Image();
        oImg.onload = () => {
            if (seq === rvxOverlay3DReqSeq) {
                rvxOverlay3DImage = oImg;
                if (typeof drawRvxSliceCanvas === 'function') drawRvxSliceCanvas();
            }
        };
        oImg.onerror = () => {
            if (seq === rvxOverlay3DReqSeq) {
                rvxOverlay3DImage = null;
            }
        };
        oImg.src = `/api/job/${jobId}/slice-3d-overlay?plane=${encodeURIComponent(rvxActivePlane)}&index=${z}&thickness_mm=${rvxMipThicknessMm}&t=${Date.now()}`;
    }
    let rvxIsLoadingSlice = false;
    let rvxProbeDebounceTimer = null;
    let rvxLastProbedHu = null;
    let rvxViewerInitialized = false;

    const RVX_CATEGORIES = {
        hepatic_artery: {
            name: 'Artère Hépatique',
            prefix: 'ART',
            color: '#ef4444',
            fillColor: 'rgba(239, 68, 68, 0.45)',
            badgeText: '🔴 Mode Graine : Artère Hépatique (Phase Artérielle)'
        },
        portal_vein: {
            name: 'Veine Porte',
            prefix: 'VP',
            color: '#c084fc',
            fillColor: 'rgba(192, 132, 252, 0.45)',
            badgeText: '🟣 Mode Graine : Veine Porte (Phase Portale)'
        },
        hepatic_vein: {
            name: 'Veine Hépatique',
            prefix: 'VSH',
            color: '#38bdf8',
            fillColor: 'rgba(56, 189, 248, 0.45)',
            badgeText: '🔵 Mode Graine : Veine Hépatique / VHM (Phase Tardive)'
        },
        all_vessels: {
            name: 'Tous Vaisseaux',
            prefix: 'GOM',
            color: '#f87171',
            fillColor: 'rgba(248, 113, 113, 0.45)',
            badgeText: '🧹 Mode Gomme : Retirer des zones mal saisies'
        },
        liver_tumour: {
            name: 'Tumeur / Lésion',
            prefix: 'TUM',
            color: '#f59e0b',
            fillColor: 'rgba(245, 158, 11, 0.45)',
            badgeText: '🧹 Mode Gomme Tumeur : Retirer les zones sélectionnées à tort'
        }
    };

    function setRvxActiveCategory(cat) {
        if (!RVX_CATEGORIES[cat]) return;
        rvxActiveCategory = cat;
        const cfg = RVX_CATEGORIES[cat];
        const badge = document.getElementById('rvxActiveModeBadge');
        if (badge) {
            badge.textContent = cfg.badgeText;
            badge.style.color = cfg.color;
            badge.style.borderColor = cfg.color;
            badge.style.background = cfg.fillColor.replace('0.45', '0.15');
        }
    }

    function updateRvxZoomLabel() {
        const lbl = document.getElementById('rvxLblZoom');
        if (lbl) lbl.textContent = `${Math.round(rvxViewZoom * 100)}%`;
        const panPad = document.getElementById('rvxPanPad');
        if (panPad) panPad.style.display = (rvxViewZoom > 1.02) ? 'grid' : 'none';
    }

    function setRvxZoomAt(newZoom, pivotCanvasX = 256, pivotCanvasY = 256) {
        const clamped = Math.max(1.0, Math.min(6.0, newZoom));
        if (clamped === 1.0) {
            rvxViewZoom = 1.0;
            rvxViewPanX = 0.0;
            rvxViewPanY = 0.0;
        } else {
            const worldX = (pivotCanvasX - 256 - rvxViewPanX) / rvxViewZoom;
            const worldY = (pivotCanvasY - 256 - rvxViewPanY) / rvxViewZoom;
            rvxViewZoom = clamped;
            rvxViewPanX = pivotCanvasX - 256 - worldX * rvxViewZoom;
            rvxViewPanY = pivotCanvasY - 256 - worldY * rvxViewZoom;
        }
        updateRvxZoomLabel();
        drawRvxSliceCanvas();
    }

    function screenToVolumeCoords(canvasX, canvasY) {
        const ox = (canvasX - 256 - rvxViewPanX) / rvxViewZoom;
        const oy = (canvasY - 256 - rvxViewPanY) / rvxViewZoom;
        const rad = -(rvxOrientation.rotationDeg * Math.PI) / 180;
        const p1x = ox * Math.cos(rad) - oy * Math.sin(rad);
        const p1y = ox * Math.sin(rad) + oy * Math.cos(rad);
        const p0x = rvxOrientation.flipH ? -p1x : p1x;
        const p0y = rvxOrientation.flipV ? -p1y : p1y;
        const vx = Math.max(0, Math.min(511, Math.round(p0x + 256)));
        const vy = Math.max(0, Math.min(511, Math.round(p0y + 256)));
        return { x: vx, y: vy };
    }

    function volumeToScreenCoords(vx, vy) {
        const p0x = vx - 256;
        const p0y = vy - 256;
        const p1x = rvxOrientation.flipH ? -p0x : p0x;
        const p1y = rvxOrientation.flipV ? -p0y : p0y;
        const rad = (rvxOrientation.rotationDeg * Math.PI) / 180;
        const ox = p1x * Math.cos(rad) - p1y * Math.sin(rad);
        const oy = p1x * Math.sin(rad) + p1y * Math.cos(rad);
        return {
            x: ox * rvxViewZoom + 256 + rvxViewPanX,
            y: oy * rvxViewZoom + 256 + rvxViewPanY
        };
    }

    let tumorLassoPoints = [];
    let tumorLassoSlices = {};
    let isDrawingTumorLasso = false;

    function updateTumorLassoSlicesBadge() {
        const badge = document.getElementById('tumorMultiSliceCountBadge');
        if (!badge) return;
        const zKeys = Object.keys(tumorLassoSlices).filter(k => (tumorLassoSlices[k] || []).length >= 3);
        const n = zKeys.length;
        badge.textContent = n === 0 ? '0 coupe entourée' : `${n} coupe(s) entourée(s)`;
    }

    function updateManualVesselUI() {
        const manualBar = document.getElementById('vesselManualControlsBar');
        const brushRow = document.getElementById('vesselBrushSizeRow');
        const countEl = document.getElementById('vesselManualPaintedCount');
        const applyBtn = document.getElementById('btnApplyManualVessel');
        if (manualBar) {
            manualBar.style.display = (rvxDrawSubMode === 'brush' || rvxDrawSubMode === 'polygon' || rvxDrawSubMode === 'eraser') ? 'flex' : 'none';
        }
        if (brushRow) {
            brushRow.style.display = (rvxDrawSubMode === 'brush' || rvxDrawSubMode === 'eraser') ? 'flex' : 'none';
        }
        const appendChkLbl = document.getElementById('vesselManualAppendChk')?.parentElement;
        if (appendChkLbl) {
            appendChkLbl.style.display = (rvxDrawSubMode === 'eraser') ? 'none' : 'inline-flex';
        }
        if (applyBtn) {
            applyBtn.style.display = (rvxDrawSubMode === 'eraser') ? 'none' : 'inline-flex';
            if (!applyBtn.disabled && rvxDrawSubMode !== 'eraser') {
                applyBtn.innerHTML = '✅ Valider Dessin &amp; Afficher en 3D';
                applyBtn.style.background = 'linear-gradient(135deg, #059669, #0284c7)';
            }
        }
        if (countEl) {
            const paintedCount = Object.values(rvxManualSlices).filter(
                sl => (sl.strokes && sl.strokes.length > 0) || (sl.polygons && sl.polygons.length > 0)
            ).length + (rvxActivePolyPoints.length >= 3 && !rvxManualSlices[rvxCurrentSliceZ]?.polygons?.length ? 1 : 0);
            countEl.textContent = rvxDrawSubMode === 'eraser'
                ? '🧹 Effacement immédiat au relâchement'
                : `${paintedCount} coupe(s) peinte(s)`;
        }
        const sliceCanvasEl = document.getElementById('rvxSliceCanvas');
        if (sliceCanvasEl) {
            const isEraserTarget = (rvxDrawSubMode === 'eraser' && ['hepatic_artery', 'portal_vein', 'hepatic_vein', 'all_vessels', 'liver_tumour'].includes(rvxActiveCategory));
            sliceCanvasEl.style.cursor = rvxPanModeActive ? 'grab' : (isEraserTarget ? 'none' : 'crosshair');
        }
    }

    function drawRvxSliceCanvas() {
        const canvas = document.getElementById('rvxSliceCanvas');
        if (!canvas) return;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;

        ctx.clearRect(0, 0, 512, 512);

        // Fond noir scanner
        ctx.fillStyle = '#000000';
        ctx.fillRect(0, 0, 512, 512);

        // 1. Dessiner la tranche CT avec zoom, pan et orientation
        if (rvxActiveImage && rvxActiveImage.complete && rvxActiveImage.naturalWidth > 0) {
            ctx.save();
            ctx.translate(256 + rvxViewPanX, 256 + rvxViewPanY);
            ctx.scale(rvxViewZoom, rvxViewZoom);
            ctx.rotate((rvxOrientation.rotationDeg * Math.PI) / 180);
            ctx.scale(rvxOrientation.flipH ? -1 : 1, rvxOrientation.flipV ? -1 : 1);
            ctx.imageSmoothingEnabled = rvxViewZoom < 2.2;
            ctx.drawImage(rvxActiveImage, -256, -256, 512, 512);
            if (rvxOverlay3DEnabled && rvxOverlay3DImage && rvxOverlay3DImage.complete && rvxOverlay3DImage.naturalWidth > 0) {
                ctx.drawImage(rvxOverlay3DImage, -256, -256, 512, 512);
            }
            ctx.restore();
        } else {
            ctx.fillStyle = '#475569';
            ctx.font = '13px Inter, sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText("Chargement de la coupe axiale CT...", 256, 256);
        }

        // 2. Grille repère discrète
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(256, 0); ctx.lineTo(256, 512);
        ctx.moveTo(0, 256); ctx.lineTo(512, 256);
        ctx.stroke();

        // 3. Dessiner les graines de chaque compartiment (Artère, Veine Porte, Veine Hépatique)
        const ZdimDraw = Math.max(2, rvxMprDims?.z || 512);
        const YdimDraw = Math.max(2, rvxMprDims?.y || 512);
        const XdimDraw = Math.max(2, rvxMprDims?.x || 512);
        ['hepatic_artery', 'portal_vein', 'hepatic_vein'].forEach(cat => {
            const cfg = RVX_CATEGORIES[cat];
            const seedsList = rvxSeeds[cat] || [];

            seedsList.forEach((seed, idx) => {
                let dispX = seed.x, dispY = seed.y, slicePos = seed.z;
                if (rvxActivePlane === 'coronal') {
                    dispX = (seed.x / (XdimDraw - 1)) * 511.0;
                    dispY = (1.0 - (seed.z / (ZdimDraw - 1))) * 511.0;
                    slicePos = seed.y;
                } else if (rvxActivePlane === 'sagittal') {
                    dispX = (seed.y / (YdimDraw - 1)) * 511.0;
                    dispY = (1.0 - (seed.z / (ZdimDraw - 1))) * 511.0;
                    slicePos = seed.x;
                }
                const pt = volumeToScreenCoords(dispX, dispY);
                const isCurrentZ = (slicePos === rvxCurrentSliceZ);
                const isNearZ = Math.abs(slicePos - rvxCurrentSliceZ) <= 3;

                if (isCurrentZ) {
                    // Graine sur la tranche active
                    ctx.save();

                    // Halo extérieur pulsant
                    ctx.beginPath();
                    ctx.arc(pt.x, pt.y, 11, 0, Math.PI * 2);
                    ctx.fillStyle = cfg.fillColor;
                    ctx.fill();
                    ctx.strokeStyle = cfg.color;
                    ctx.lineWidth = 2;
                    ctx.stroke();

                    // Cœur blanc
                    ctx.beginPath();
                    ctx.arc(pt.x, pt.y, 3.5, 0, Math.PI * 2);
                    ctx.fillStyle = '#ffffff';
                    ctx.fill();

                    // Réticule en croix
                    ctx.beginPath();
                    ctx.strokeStyle = cfg.color;
                    ctx.lineWidth = 1.5;
                    ctx.moveTo(pt.x - 16, pt.y); ctx.lineTo(pt.x - 5, pt.y);
                    ctx.moveTo(pt.x + 5, pt.y); ctx.lineTo(pt.x + 16, pt.y);
                    ctx.moveTo(pt.x, pt.y - 16); ctx.lineTo(pt.x, pt.y - 5);
                    ctx.moveTo(pt.x, pt.y + 5); ctx.lineTo(pt.x, pt.y + 16);
                    ctx.stroke();

                    // Étiquette texte
                    const huStr = seed.hu != null ? ` • ${Math.round(seed.hu)} HU` : '';
                    const tag = `${cfg.prefix} #${idx + 1}${huStr}`;
                    ctx.font = 'bold 11px Inter, sans-serif';
                    ctx.textAlign = 'left';
                    const textWidth = ctx.measureText(tag).width;
                    const pillX = Math.min(512 - textWidth - 14, Math.max(4, pt.x + 12));
                    const pillY = Math.max(16, pt.y - 12);

                    ctx.fillStyle = 'rgba(15, 23, 42, 0.88)';
                    ctx.strokeStyle = cfg.color;
                    ctx.lineWidth = 1;
                    ctx.beginPath();
                    if (ctx.roundRect) {
                        ctx.roundRect(pillX, pillY - 12, textWidth + 10, 18, 4);
                    } else {
                        ctx.rect(pillX, pillY - 12, textWidth + 10, 18);
                    }
                    ctx.fill();
                    ctx.stroke();

                    ctx.fillStyle = '#ffffff';
                    ctx.fillText(tag, pillX + 5, pillY + 1);

                    ctx.restore();

                } else if (isNearZ) {
                    // Graine sur tranche adjacente (effet fantôme)
                    ctx.save();
                    ctx.setLineDash([3, 3]);
                    ctx.strokeStyle = cfg.color;
                    ctx.lineWidth = 1.5;
                    ctx.globalAlpha = 0.5;

                    ctx.beginPath();
                    ctx.arc(pt.x, pt.y, 6, 0, Math.PI * 2);
                    ctx.stroke();

                    ctx.font = '9px Inter, sans-serif';
                    ctx.fillStyle = cfg.color;
                    ctx.textAlign = 'left';
                    ctx.fillText(`${cfg.prefix} (Z:${seed.z})`, pt.x + 9, pt.y + 3);

                    ctx.restore();
                }
            });
        });

            // 3.b Dessiner le contour Lasso / Polygone de découpage tumoral s'il est en cours
        const floatingLassoBar = document.getElementById('rvxFloatingLassoBar');
        const activeLassoPts = (tumorLassoPoints && tumorLassoPoints.length > 0)
            ? tumorLassoPoints
            : (tumorLassoSlices[rvxCurrentSliceZ] || []);
        const totalLassoSlicesCount = Object.keys(tumorLassoSlices).filter(k => (tumorLassoSlices[k] || []).length >= 3).length;
        if (floatingLassoBar) {
            floatingLassoBar.style.display = ((activeLassoPts.length >= 3 || totalLassoSlicesCount > 0) && !isDrawingTumorLasso && rvxActiveCategory === 'tumor_cutout_lasso')
                ? 'flex'
                : 'none';
        }
        if (activeLassoPts && activeLassoPts.length > 0) {
            ctx.save();
            ctx.beginPath();
            activeLassoPts.forEach((p, i) => {
                const sp = volumeToScreenCoords(p.x, p.y);
                if (i === 0) ctx.moveTo(sp.x, sp.y);
                else ctx.lineTo(sp.x, sp.y);
            });
            if (activeLassoPts.length >= 3) {
                ctx.closePath();
                ctx.fillStyle = 'rgba(245, 158, 11, 0.26)';
                ctx.fill();
            }
            ctx.strokeStyle = '#fbbf24';
            ctx.lineWidth = 2.2;
            ctx.setLineDash(isDrawingTumorLasso ? [4, 3] : []);
            ctx.stroke();

            activeLassoPts.forEach((p, i) => {
                if (i === 0 || i === activeLassoPts.length - 1 || i % 4 === 0) {
                    const sp = volumeToScreenCoords(p.x, p.y);
                    ctx.beginPath();
                    ctx.arc(sp.x, sp.y, i === 0 ? 4.5 : 2.5, 0, Math.PI * 2);
                    ctx.fillStyle = i === 0 ? '#ffffff' : '#fbbf24';
                    ctx.fill();
                }
            });
            ctx.restore();
        }

        // 3.c Dessiner les coups de pinceau / contours manuels (style 3D Slicer Paint / Draw)
        if (['hepatic_artery', 'portal_vein', 'hepatic_vein', 'all_vessels', 'liver_tumour'].includes(rvxActiveCategory)) {
            const vCfg = RVX_CATEGORIES[rvxActiveCategory] || RVX_CATEGORIES.portal_vein;
            const curSliceDraw = rvxManualSlices[rvxCurrentSliceZ];
            if (curSliceDraw) {
                ctx.save();
                // Polygons fermés
                (curSliceDraw.polygons || []).forEach(poly => {
                    if (poly.length < 3) return;
                    ctx.beginPath();
                    poly.forEach((p, idx) => {
                        const sp = volumeToScreenCoords(p[0], p[1]);
                        if (idx === 0) ctx.moveTo(sp.x, sp.y);
                        else ctx.lineTo(sp.x, sp.y);
                    });
                    ctx.closePath();
                    ctx.fillStyle = vCfg.fillColor;
                    ctx.fill();
                    ctx.strokeStyle = vCfg.color;
                    ctx.lineWidth = 2;
                    ctx.stroke();
                });

                // Coups de pinceau
                (curSliceDraw.strokes || []).forEach(st => {
                    const pts = st.points || [];
                    if (pts.length === 0) return;
                    const rScreen = Math.max(1.5, (st.radius || 6) * rvxViewZoom);
                    ctx.save();
                    const stColor = st.isEraser ? '#22c55e' : vCfg.color;
                    ctx.strokeStyle = stColor;
                    ctx.fillStyle = stColor;
                    ctx.globalAlpha = 0.58;
                    ctx.lineCap = 'round';
                    ctx.lineJoin = 'round';
                    ctx.lineWidth = rScreen * 2;
                    if (pts.length === 1) {
                        const sp = volumeToScreenCoords(pts[0][0], pts[0][1]);
                        ctx.beginPath();
                        ctx.arc(sp.x, sp.y, rScreen, 0, Math.PI * 2);
                        ctx.fill();
                    } else {
                        ctx.beginPath();
                        pts.forEach((p, idx) => {
                            const sp = volumeToScreenCoords(p[0], p[1]);
                            if (idx === 0) ctx.moveTo(sp.x, sp.y);
                            else ctx.lineTo(sp.x, sp.y);
                        });
                        ctx.stroke();
                    }
                    ctx.restore();
                });
                ctx.restore();
            }

            // Contour polygone en cours de tracé
            if (rvxActivePolyPoints && rvxActivePolyPoints.length > 0) {
                ctx.save();
                ctx.beginPath();
                rvxActivePolyPoints.forEach((p, idx) => {
                    const sp = volumeToScreenCoords(p[0], p[1]);
                    if (idx === 0) ctx.moveTo(sp.x, sp.y);
                    else ctx.lineTo(sp.x, sp.y);
                });
                if (rvxActivePolyPoints.length >= 3) {
                    ctx.closePath();
                    ctx.fillStyle = vCfg.fillColor;
                    ctx.fill();
                }
                ctx.strokeStyle = vCfg.color;
                ctx.lineWidth = 2;
                ctx.setLineDash([4, 3]);
                ctx.stroke();
                ctx.restore();
            }

            // Aperçu du cercle de pinceau ou gomme sous le curseur
            if ((rvxDrawSubMode === 'brush' || rvxDrawSubMode === 'eraser') && rvxLastCursorVol) {
                const sp = volumeToScreenCoords(rvxLastCursorVol.x, rvxLastCursorVol.y);
                const radScreen = Math.max(3, rvxBrushRadiusPx * rvxViewZoom);
                ctx.save();
                ctx.beginPath();
                ctx.arc(sp.x, sp.y, radScreen, 0, Math.PI * 2);
                if (rvxDrawSubMode === 'eraser') {
                    ctx.fillStyle = 'rgba(34, 197, 94, 0.20)';
                    ctx.fill();
                    ctx.strokeStyle = '#22c55e';
                    ctx.lineWidth = 2.2;
                    ctx.stroke();
                    ctx.beginPath();
                    ctx.arc(sp.x, sp.y, 1.8, 0, Math.PI * 2);
                    ctx.fillStyle = '#22c55e';
                    ctx.fill();
                } else {
                    ctx.strokeStyle = vCfg.color;
                    ctx.lineWidth = 1.8;
                    ctx.stroke();
                }
                ctx.restore();
            }
        }

        // 4. Repère discret en bas à gauche de la coupe
        ctx.save();
        ctx.font = '10px Inter, sans-serif';
        ctx.fillStyle = 'rgba(255, 255, 255, 0.55)';
        ctx.textAlign = 'left';
        const pTag = rvxActivePhase === 'arterial' ? 'Artérielle' : (rvxActivePhase === 'venous' ? 'Tardive' : 'Portale');
        const planeTag = rvxActivePlane.charAt(0).toUpperCase() + rvxActivePlane.slice(1);
        const mipTag = rvxMipThicknessMm > 0 ? ` • MIP ${rvxMipThicknessMm}mm` : '';
        ctx.fillText(`${planeTag}${mipTag} • Phase ${pTag} • ${rvxCurrentSliceZ + 1}/${rvxMaxSliceZ + 1} • ${rvxWindowing.ww}W/${rvxWindowing.wl}L`, 10, 502);
        ctx.restore();
    }

    let rvxSliceReqSeq = 0;
    let rvxPendingSliceArgs = null;
    let rvxLoadingSpinnerTimer = null;

    async function loadRvxSlice(jobId, z) {
        if (!jobId) return;

        // Si une coupe est déjà en cours de téléchargement, on mémorise uniquement la dernière coupe demandée
        if (rvxIsLoadingSlice) {
            rvxPendingSliceArgs = { jobId, z };
            return;
        }

        const reqId = ++rvxSliceReqSeq;
        rvxIsLoadingSlice = true;
        const loadingEl = document.getElementById('rvxSliceLoading');

        if (rvxLoadingSpinnerTimer) clearTimeout(rvxLoadingSpinnerTimer);
        rvxLoadingSpinnerTimer = setTimeout(() => {
            if (rvxIsLoadingSlice && reqId === rvxSliceReqSeq && loadingEl) {
                loadingEl.style.display = 'flex';
            }
        }, 180);

        const sliceUrl = `/api/mpr/${jobId}/slice?plane=${rvxActivePlane}&phase=${rvxActivePhase}&index=${z}&thickness_mm=${rvxMipThicknessMm}&ww=${rvxWindowing.ww}&wl=${rvxWindowing.wl}`;
        const img = new Image();
        img.crossOrigin = "anonymous";

        const finishLoad = () => {
            if (rvxLoadingSpinnerTimer) {
                clearTimeout(rvxLoadingSpinnerTimer);
                rvxLoadingSpinnerTimer = null;
            }
            rvxIsLoadingSlice = false;
            if (loadingEl) loadingEl.style.display = 'none';
            if (rvxPendingSliceArgs) {
                const next = rvxPendingSliceArgs;
                rvxPendingSliceArgs = null;
                if (next.z !== z || next.jobId !== jobId) {
                    loadRvxSlice(next.jobId, next.z);
                }
            }
        };

        const safetyTimeout = setTimeout(() => {
            if (reqId === rvxSliceReqSeq && rvxIsLoadingSlice) {
                finishLoad();
            }
        }, 3500);

        img.onload = () => {
            clearTimeout(safetyTimeout);
            if (reqId === rvxSliceReqSeq) {
                rvxActiveImage = img;
            }
            finishLoad();
            drawRvxSliceCanvas();
        };
        img.onerror = () => {
            clearTimeout(safetyTimeout);
            console.error("Échec du chargement de la coupe CT R-Vessel-X:", sliceUrl);
            finishLoad();
            drawRvxSliceCanvas();
        };
        img.src = sliceUrl;
        refreshRvx3DOverlay(jobId, z);
    }

    function updateRvxSliceLabel() {
        const lbl = document.getElementById('rvxLblSliceZ');
        if (lbl) {
            const axisTag = rvxActivePlane === 'coronal' ? 'Coronal Y' : (rvxActivePlane === 'sagittal' ? 'Sagittal X' : 'Coupe Z');
            lbl.textContent = `${axisTag}: ${rvxCurrentSliceZ + 1} / ${rvxMaxSliceZ + 1}`;
        }
    }

    function renderRvxSeedBadges() {
        const container = document.getElementById('rvxSeedBadgesList');
        const countEl = document.getElementById('rvxSeedCounts');
        if (!container) return;

        const artList = rvxSeeds.hepatic_artery || [];
        const pvList = rvxSeeds.portal_vein || [];
        const hvList = rvxSeeds.hepatic_vein || [];
        const total = artList.length + pvList.length + hvList.length;

        if (countEl) {
            countEl.textContent = `${total} graine(s) (${artList.length} Art, ${pvList.length} VP, ${hvList.length} VSH)`;
        }

        container.innerHTML = '';
        if (total === 0) {
            container.innerHTML = `<span style="font-size: 0.7rem; color: var(--text-dim); font-style: italic;">Sélectionnez « Graine Artère », « Graine Veine Porte » ou « Graine Veine Hépatique » puis cliquez sur la coupe CT.</span>`;
            return;
        }

        ['hepatic_artery', 'portal_vein', 'hepatic_vein'].forEach(cat => {
            const cfg = RVX_CATEGORIES[cat];
            (rvxSeeds[cat] || []).forEach((seed, idx) => {
                const badge = document.createElement('div');
                badge.className = 'rvx-seed-badge';
                badge.style.cssText = `display: inline-flex; align-items: center; gap: 0.35rem; background: ${cfg.fillColor.replace('0.45', '0.12')}; border: 1px solid ${cfg.color}; border-radius: 4px; padding: 0.2rem 0.45rem; font-size: 0.7rem; cursor: pointer; user-select: none; transition: transform 0.1s;`;
                badge.title = `Cliquer pour afficher la coupe Z=${seed.z} • X:${seed.x}, Y:${seed.y}`;

                const isCurrentZ = (seed.z === rvxCurrentSliceZ);
                if (isCurrentZ) {
                    badge.style.boxShadow = `0 0 6px ${cfg.color}`;
                    badge.style.borderColor = '#fff';
                }

                badge.innerHTML = `
                    <span style="width: 7px; height: 7px; border-radius: 50%; background: ${cfg.color}; display: inline-block;"></span>
                    <span style="font-weight: 600; color: #fff;">${cfg.prefix} #${idx + 1} (Z:${seed.z})</span>
                    ${seed.hu != null ? `<span style="color: var(--text-dim); font-size: 0.66rem;">${Math.round(seed.hu)} HU</span>` : ''}
                    <button type="button" class="rvx-btn-del-seed" title="Supprimer cette graine" style="background: none; border: none; color: #f87171; cursor: pointer; font-size: 0.75rem; padding: 0 0.1rem; line-height: 1;">✕</button>
                `;

                // Clic sur le badge : saut à la coupe Z
                badge.onclick = (e) => {
                    if (e.target.classList.contains('rvx-btn-del-seed')) return;
                    rvxCurrentSliceZ = seed.z;
                    const slider = document.getElementById('rvxSliderSliceZ');
                    if (slider) slider.value = rvxCurrentSliceZ;
                    updateRvxSliceLabel();
                    loadRvxSlice(currentJobId, rvxCurrentSliceZ);
                };

                // Clic sur supprimer
                const delBtn = badge.querySelector('.rvx-btn-del-seed');
                if (delBtn) {
                    delBtn.onclick = (e) => {
                        e.stopPropagation();
                        rvxSeeds[cat] = rvxSeeds[cat].filter(s => s.id !== seed.id);
                        renderRvxSeedBadges();
                        drawRvxSliceCanvas();
                    };
                }

                container.appendChild(badge);
            });
        });
    }

    function setupRvxCanvasEvents() {
        const canvas = document.getElementById('rvxSliceCanvas');
        if (!canvas) return;

        // Pan (clic droit ou molette cliquée ou Alt+clic gauche) + Tracé Lasso Tumoral
        canvas.addEventListener('contextmenu', (e) => e.preventDefault());

        canvas.addEventListener('wheel', (e) => {
            e.preventDefault();
            if (e.shiftKey) {
                rvxViewPanX -= e.deltaX * 0.6;
                rvxViewPanY -= e.deltaY * 0.6;
                drawRvxSliceCanvas();
                return;
            }
            const rect = canvas.getBoundingClientRect();
            const scaleX = canvas.width / rect.width;
            const scaleY = canvas.height / rect.height;
            const canvasX = (e.clientX - rect.left) * scaleX;
            const canvasY = (e.clientY - rect.top) * scaleY;
            const factor = e.deltaY < 0 ? 1.18 : (1 / 1.18);
            setRvxZoomAt(rvxViewZoom * factor, canvasX, canvasY);
        }, { passive: false });

        canvas.addEventListener('mousedown', (e) => {
            if (e.button === 2 || e.button === 1 || (e.button === 0 && (e.altKey || rvxPanModeActive))) {
                e.preventDefault();
                isPanningRvxSlice = true;
                rvxPanStartClient = { x: e.clientX, y: e.clientY };
                rvxPanStartOffset = { x: rvxViewPanX, y: rvxViewPanY };
                canvas.style.cursor = 'grabbing';
                return;
            }
            if (e.button !== 0) return;
            const rect = canvas.getBoundingClientRect();
            const scaleX = canvas.width / rect.width;
            const scaleY = canvas.height / rect.height;
            const canvasX = (e.clientX - rect.left) * scaleX;
            const canvasY = (e.clientY - rect.top) * scaleY;
            const coords = screenToVolumeCoords(canvasX, canvasY);

            if (rvxActiveCategory === 'tumor_cutout_lasso') {
                isDrawingTumorLasso = true;
                if (!e.shiftKey && tumorLassoPoints.length > 12) {
                    tumorLassoPoints = [coords];
                } else {
                    tumorLassoPoints.push(coords);
                }
                drawRvxSliceCanvas();
                return;
            }

            if (['hepatic_artery', 'portal_vein', 'hepatic_vein', 'all_vessels', 'liver_tumour'].includes(rvxActiveCategory)) {
                if (rvxDrawSubMode === 'brush' || rvxDrawSubMode === 'eraser') {
                    if (!rvxManualSlices[rvxCurrentSliceZ]) {
                        rvxManualSlices[rvxCurrentSliceZ] = { strokes: [], polygons: [] };
                    }
                    rvxActiveBrushStroke = { points: [[coords.x, coords.y]], radius: rvxBrushRadiusPx, isEraser: (rvxDrawSubMode === 'eraser') };
                    rvxManualSlices[rvxCurrentSliceZ].strokes.push(rvxActiveBrushStroke);
                    updateManualVesselUI();
                    drawRvxSliceCanvas();
                } else if (rvxDrawSubMode === 'polygon') {
                    isDrawingManualPoly = true;
                    rvxActivePolyPoints.push([coords.x, coords.y]);
                    updateManualVesselUI();
                    drawRvxSliceCanvas();
                }
            }
        });

        window.addEventListener('mouseup', () => {
            if (isPanningRvxSlice) {
                isPanningRvxSlice = false;
                const isEraserTarget = (rvxDrawSubMode === 'eraser' && ['hepatic_artery', 'portal_vein', 'hepatic_vein', 'all_vessels', 'liver_tumour'].includes(rvxActiveCategory));
                canvas.style.cursor = rvxPanModeActive ? 'grab' : (isEraserTarget ? 'none' : 'crosshair');
            }
            if (isDrawingTumorLasso) {
                isDrawingTumorLasso = false;
                if (tumorLassoPoints && tumorLassoPoints.length >= 3) {
                    tumorLassoSlices[rvxCurrentSliceZ] = tumorLassoPoints.slice();
                    tumorLassoPoints = [];
                    if (typeof updateTumorLassoSlicesBadge === 'function') updateTumorLassoSlicesBadge();
                }
                drawRvxSliceCanvas();
            }
            if (rvxActiveBrushStroke) {
                const finishedStroke = rvxActiveBrushStroke;
                rvxActiveBrushStroke = null;
                updateManualVesselUI();
                drawRvxSliceCanvas();
                if (finishedStroke.isEraser && currentJobId) {
                    (async () => {
                        const slicesPayload = Object.entries(rvxManualSlices)
                            .map(([zKey, data]) => ({
                                z: parseInt(zKey, 10),
                                plane: rvxActivePlane,
                                phase: rvxActivePhase,
                                index: parseInt(zKey, 10),
                                thickness_mm: rvxMipThicknessMm,
                                img_w: 512,
                                img_h: 512,
                                strokes: data.strokes || [],
                                polygons: data.polygons || []
                            }))
                            .filter(s => s.strokes.length > 0 || s.polygons.length > 0);
                        if (slicesPayload.length === 0) return;
                        const statusMsg = document.getElementById('medsam2StatusMsg');
                        if (statusMsg) {
                            statusMsg.style.color = '#fca5a5';
                            statusMsg.textContent = '⏳ Effacement en 3D en cours...';
                        }
                        try {
                            const res = await fetch(`/api/job/${currentJobId}/erase-mpr-mip-3d`, {
                                method: 'POST',
                                headers: { 'Content-Type': 'application/json' },
                                body: JSON.stringify({
                                    category: rvxActiveCategory,
                                    slabs: slicesPayload
                                })
                            });
                            const d = await res.json();
                            if (!res.ok) throw new Error(d.detail || "Échec du gommage 3D");
                            rvxManualSlices = {};
                            rvxActivePolyPoints = [];
                            const infoRes = d.erased || {};
                            if (statusMsg) {
                                statusMsg.style.color = '#34d399';
                                statusMsg.textContent = `🧹 ${infoRes.label || 'Zone'} : effacement appliqué en 3D (${infoRes.removed_triangles ?? 0} élément(s) retiré(s)).`;
                            }
                            drawRvxSliceCanvas();
                            await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] }, true);
                            if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                        } catch (err) {
                            if (statusMsg) {
                                statusMsg.style.color = '#f87171';
                                statusMsg.textContent = `❌ ${err.message}`;
                            }
                        }
                    })();
                }
            }
            if (isDrawingManualPoly) {
                isDrawingManualPoly = false;
                drawRvxSliceCanvas();
            }
        });

        // Double-clic : valide le lasso tumoral OU ferme le contour manuel de vaisseau
        canvas.addEventListener('dblclick', (e) => {
            if (rvxActiveCategory === 'tumor_cutout_lasso' && tumorLassoPoints && tumorLassoPoints.length >= 3) {
                e.preventDefault();
                const applyBtn = document.getElementById('btnApplyTumorCutout');
                if (applyBtn && !applyBtn.disabled) applyBtn.click();
            } else if (['hepatic_artery', 'portal_vein', 'hepatic_vein', 'liver_tumour'].includes(rvxActiveCategory) && rvxDrawSubMode === 'polygon' && rvxActivePolyPoints.length >= 3) {
                e.preventDefault();
                if (!rvxManualSlices[rvxCurrentSliceZ]) {
                    rvxManualSlices[rvxCurrentSliceZ] = { strokes: [], polygons: [] };
                }
                rvxManualSlices[rvxCurrentSliceZ].polygons.push(rvxActivePolyPoints.slice());
                rvxActivePolyPoints = [];
                updateManualVesselUI();
                drawRvxSliceCanvas();
            }
        });

        // Survol : Pan, Coordonnées réelles, tracé Lasso en cours et sonde HU temps réel
        canvas.addEventListener('mousemove', (e) => {
            const rect = canvas.getBoundingClientRect();
            const scaleX = canvas.width / rect.width;
            const scaleY = canvas.height / rect.height;
            if (isPanningRvxSlice) {
                rvxViewPanX = rvxPanStartOffset.x + (e.clientX - rvxPanStartClient.x) * scaleX;
                rvxViewPanY = rvxPanStartOffset.y + (e.clientY - rvxPanStartClient.y) * scaleY;
                drawRvxSliceCanvas();
                return;
            }
            const canvasX = (e.clientX - rect.left) * scaleX;
            const canvasY = (e.clientY - rect.top) * scaleY;

            const coords = screenToVolumeCoords(canvasX, canvasY);
            rvxLastCursorVol = coords;
            if (isDrawingTumorLasso && rvxActiveCategory === 'tumor_cutout_lasso') {
                const last = tumorLassoPoints[tumorLassoPoints.length - 1];
                if (!last || Math.hypot(coords.x - last.x, coords.y - last.y) >= 3) {
                    tumorLassoPoints.push(coords);
                    drawRvxSliceCanvas();
                }
            } else if (rvxActiveBrushStroke && (rvxDrawSubMode === 'brush' || rvxDrawSubMode === 'eraser')) {
                const pts = rvxActiveBrushStroke.points;
                const last = pts[pts.length - 1];
                if (!last || Math.hypot(coords.x - last[0], coords.y - last[1]) >= 2) {
                    pts.push([coords.x, coords.y]);
                    drawRvxSliceCanvas();
                }
            } else if (isDrawingManualPoly && rvxDrawSubMode === 'polygon') {
                const last = rvxActivePolyPoints[rvxActivePolyPoints.length - 1];
                if (!last || Math.hypot(coords.x - last[0], coords.y - last[1]) >= 3) {
                    rvxActivePolyPoints.push([coords.x, coords.y]);
                    drawRvxSliceCanvas();
                }
            } else if ((rvxDrawSubMode === 'brush' || rvxDrawSubMode === 'eraser') && ['hepatic_artery', 'portal_vein', 'hepatic_vein', 'all_vessels', 'liver_tumour'].includes(rvxActiveCategory)) {
                drawRvxSliceCanvas();
            }
            const coordsEl = document.getElementById('rvxCursorCoords');
            if (coordsEl) {
                coordsEl.textContent = `X: ${coords.x}, Y: ${coords.y} (Coupe Z: ${rvxCurrentSliceZ})`;
            }

            // Débounce de la sonde HU (adaptée au plan Axial / Coronal / Sagittal)
            if (rvxProbeDebounceTimer) clearTimeout(rvxProbeDebounceTimer);
            rvxProbeDebounceTimer = setTimeout(async () => {
                if (!currentJobId) return;
                let pz = rvxCurrentSliceZ, py = coords.y, px = coords.x;
                if (rvxActivePlane === 'coronal') {
                    pz = Math.max(0, Math.min((rvxMprDims.z || 567) - 1, Math.round((1 - coords.y / 511) * ((rvxMprDims.z || 567) - 1))));
                    py = rvxCurrentSliceZ;
                    px = Math.max(0, Math.min((rvxMprDims.x || 512) - 1, coords.x));
                } else if (rvxActivePlane === 'sagittal') {
                    pz = Math.max(0, Math.min((rvxMprDims.z || 567) - 1, Math.round((1 - coords.y / 511) * ((rvxMprDims.z || 567) - 1))));
                    py = Math.max(0, Math.min((rvxMprDims.y || 512) - 1, coords.x));
                    px = rvxCurrentSliceZ;
                }
                try {
                    const res = await fetch(`/api/job/${currentJobId}/probe-voxel?z=${pz}&y=${py}&x=${px}&phase=${rvxActivePhase}`);
                    if (!res.ok) return;
                    const data = await res.json();
                    if (data && data.valid) {
                        rvxLastProbedHu = data.hu;
                        const huEl = document.getElementById('rvxCursorHu');
                        if (huEl) {
                            const val = Math.round(data.hu);
                            huEl.textContent = `Densité : ${val} HU`;
                            if (val >= 120) {
                                huEl.style.color = '#38bdf8'; // Contraste vasculaire
                            } else if (val >= 40) {
                                huEl.style.color = '#34d399'; // Foie sain
                            } else if (val >= -20) {
                                huEl.style.color = '#fbbf24'; // Graisseuse
                            } else {
                                huEl.style.color = '#94a3b8';
                            }
                        }
                    }
                } catch (_) {}
            }, 50);
        });

        // Clic : Placement d'une nouvelle graine d'annotation OU Détourage Tumeur 3D MedSAM2
        canvas.addEventListener('click', async (e) => {
            if (!currentJobId) {
                alert("Veuillez sélectionner ou charger une analyse d'abord.");
                return;
            }
            if (rvxActiveCategory === 'tumor_cutout_lasso' || rvxPanModeActive) {
                return;
            }
            if (['hepatic_artery', 'portal_vein', 'hepatic_vein'].includes(rvxActiveCategory) && rvxDrawSubMode !== 'seed') {
                return;
            }
            if (rvxActiveCategory === 'medsam2_tumor') {
                const rect = canvas.getBoundingClientRect();
                const scaleX = canvas.width / rect.width;
                const scaleY = canvas.height / rect.height;
                const canvasX = (e.clientX - rect.left) * scaleX;
                const canvasY = (e.clientY - rect.top) * scaleY;
                const coords = screenToVolumeCoords(canvasX, canvasY);
                const Zdim = rvxMprDims?.z || 512;
                let tZ = rvxCurrentSliceZ, tY = coords.y, tX = coords.x;
                if (rvxActivePlane === 'coronal') {
                    tZ = Math.max(0, Math.min(Zdim - 1, (Zdim - 1) - coords.y));
                    tY = rvxCurrentSliceZ;
                    tX = coords.x;
                } else if (rvxActivePlane === 'sagittal') {
                    tZ = Math.max(0, Math.min(Zdim - 1, (Zdim - 1) - coords.y));
                    tY = coords.x;
                    tX = rvxCurrentSliceZ;
                }
                const mStatus = document.getElementById('medsam2StatusMsg');
                if (mStatus) {
                    mStatus.style.color = '#38bdf8';
                    mStatus.textContent = `⏳ Propagation 3D MedSAM2 (${rvxActivePhase}) depuis Z=${tZ} (X=${tX}, Y=${tY})...`;
                }
                try {
                    const res = await fetch(`/api/job/${currentJobId}/medsam2-segment-tumor`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            z_idx: tZ,
                            x_px: tX,
                            y_px: tY,
                            phase: rvxActivePhase || 'portal',
                            append_existing: true
                        })
                    });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec segmentation tumorale MedSAM2");
                    if (mStatus) {
                        mStatus.style.color = '#34d399';
                        mStatus.textContent = `✅ Tumeur 3D segmentée : ${d.tumor?.volume_ml ?? 0} mL (${d.tumor?.slices_spanned ?? 1} coupes) — Marges R0 recalculées !`;
                    }
                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] });
                    if (d.advanced_liver_analysis) {
                        if (currentResultData) currentResultData.advanced_liver_analysis = d.advanced_liver_analysis;
                        renderAdvancedLiverDashboard(d.advanced_liver_analysis);
                    }
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    if (mStatus) {
                        mStatus.style.color = '#f87171';
                        mStatus.textContent = `❌ ${err.message}`;
                    }
                }
                return;
            }

            const rect = canvas.getBoundingClientRect();
            const scaleX = canvas.width / rect.width;
            const scaleY = canvas.height / rect.height;
            const canvasX = (e.clientX - rect.left) * scaleX;
            const canvasY = (e.clientY - rect.top) * scaleY;

            const coords = screenToVolumeCoords(canvasX, canvasY);
            if (!['hepatic_artery', 'portal_vein', 'hepatic_vein'].includes(rvxActiveCategory)) {
                return;
            }
            const cfg = RVX_CATEGORIES[rvxActiveCategory] || RVX_CATEGORIES.portal_vein;

            const ZdimSeed = Math.max(2, rvxMprDims?.z || 512);
            const YdimSeed = Math.max(2, rvxMprDims?.y || 512);
            const XdimSeed = Math.max(2, rvxMprDims?.x || 512);
            let sz = rvxCurrentSliceZ, sy = coords.y, sx = coords.x;
            if (rvxActivePlane === 'coronal') {
                sz = Math.max(0, Math.min(ZdimSeed - 1, Math.round((1.0 - (coords.y / 511.0)) * (ZdimSeed - 1))));
                sy = rvxCurrentSliceZ;
                sx = Math.max(0, Math.min(XdimSeed - 1, Math.round((coords.x / 511.0) * (XdimSeed - 1))));
            } else if (rvxActivePlane === 'sagittal') {
                sz = Math.max(0, Math.min(ZdimSeed - 1, Math.round((1.0 - (coords.y / 511.0)) * (ZdimSeed - 1))));
                sy = Math.max(0, Math.min(YdimSeed - 1, Math.round((coords.x / 511.0) * (YdimSeed - 1))));
                sx = rvxCurrentSliceZ;
            }

            // Récupérer la densité HU précise
            let hu = rvxLastProbedHu;
            try {
                const res = await fetch(`/api/job/${currentJobId}/probe-voxel?z=${sz}&y=${sy}&x=${sx}&phase=${rvxActivePhase}`);
                if (res.ok) {
                    const probeData = await res.json();
                    if (probeData.valid) hu = probeData.hu;
                }
            } catch (_) {}

            const seedCount = (rvxSeeds[rvxActiveCategory] || []).length + 1;
            const newSeed = {
                id: `seed_${Date.now()}_${Math.floor(Math.random() * 1000)}`,
                z: sz,
                y: sy,
                x: sx,
                category: rvxActiveCategory,
                label: `${cfg.prefix} #${seedCount} (Z:${sz})`,
                hu: hu
            };

            rvxSeeds[rvxActiveCategory].push(newSeed);
            renderRvxSeedBadges();
            drawRvxSliceCanvas();
        });
    }

    function setupRvxViewerControls() {
        // Navigation Slider Z
        const sliderZ = document.getElementById('rvxSliderSliceZ');
        if (sliderZ) {
            sliderZ.oninput = (e) => {
                rvxCurrentSliceZ = parseInt(e.target.value);
                updateRvxSliceLabel();
                loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            };
        }

        // Boutons Tranche Précédente / Suivante
        document.getElementById('rvxBtnPrevSlice')?.addEventListener('click', () => {
            if (rvxCurrentSliceZ > 0) {
                rvxCurrentSliceZ--;
                if (sliderZ) sliderZ.value = rvxCurrentSliceZ;
                updateRvxSliceLabel();
                loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            }
        });

        document.getElementById('rvxBtnNextSlice')?.addEventListener('click', () => {
            if (rvxCurrentSliceZ < rvxMaxSliceZ) {
                rvxCurrentSliceZ++;
                if (sliderZ) sliderZ.value = rvxCurrentSliceZ;
                updateRvxSliceLabel();
                loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            }
        });

        // Navigation au clavier dans les coupes scanner (Flèches Haut/Droite = +1, Bas/Gauche = -1, Shift = ±5)
        window.addEventListener('keydown', (e) => {
            if (!['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) return;
            const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : '';
            if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
            const pane = document.getElementById('tab4SubpaneCtLasso');
            if (!pane || pane.offsetParent === null || !currentJobId) return;

            e.preventDefault();
            const step = e.shiftKey ? 5 : 1;
            const delta = (e.key === 'ArrowUp' || e.key === 'ArrowRight') ? step : -step;
            const nextZ = Math.max(0, Math.min(rvxMaxSliceZ, rvxCurrentSliceZ + delta));
            if (nextZ !== rvxCurrentSliceZ) {
                rvxCurrentSliceZ = nextZ;
                if (sliderZ) sliderZ.value = rvxCurrentSliceZ;
                updateRvxSliceLabel();
                loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            }
        });

        // Sauts Anatomiques Rapides
        document.getElementById('rvxJumpHilum')?.addEventListener('click', () => {
            rvxCurrentSliceZ = Math.round(rvxMaxSliceZ * 0.45);
            if (sliderZ) sliderZ.value = rvxCurrentSliceZ;
            updateRvxSliceLabel();
            loadRvxSlice(currentJobId, rvxCurrentSliceZ);
        });

        document.getElementById('rvxJumpBifurcation')?.addEventListener('click', () => {
            rvxCurrentSliceZ = Math.round(rvxMaxSliceZ * 0.52);
            if (sliderZ) sliderZ.value = rvxCurrentSliceZ;
            updateRvxSliceLabel();
            loadRvxSlice(currentJobId, rvxCurrentSliceZ);
        });

        document.getElementById('rvxJumpDome')?.addEventListener('click', () => {
            rvxCurrentSliceZ = Math.round(rvxMaxSliceZ * 0.70);
            if (sliderZ) sliderZ.value = rvxCurrentSliceZ;
            updateRvxSliceLabel();
            loadRvxSlice(currentJobId, rvxCurrentSliceZ);
        });

        // Barre d'outils d'orientation
        document.getElementById('rvxBtnRotateCW')?.addEventListener('click', () => {
            rvxOrientation.rotationDeg = (rvxOrientation.rotationDeg + 90) % 360;
            drawRvxSliceCanvas();
        });

        document.getElementById('rvxBtnRotateCCW')?.addEventListener('click', () => {
            rvxOrientation.rotationDeg = (rvxOrientation.rotationDeg - 90 + 360) % 360;
            drawRvxSliceCanvas();
        });

        const btnFlipV = document.getElementById('rvxBtnFlipV');
        if (btnFlipV) {
            btnFlipV.onclick = () => {
                rvxOrientation.flipV = !rvxOrientation.flipV;
                btnFlipV.style.borderColor = rvxOrientation.flipV ? '#38bdf8' : 'var(--border-color)';
                btnFlipV.style.color = rvxOrientation.flipV ? '#38bdf8' : 'var(--text-main)';
                drawRvxSliceCanvas();
            };
        }

        const btnFlipH = document.getElementById('rvxBtnFlipH');
        if (btnFlipH) {
            btnFlipH.onclick = () => {
                rvxOrientation.flipH = !rvxOrientation.flipH;
                btnFlipH.style.borderColor = rvxOrientation.flipH ? '#38bdf8' : 'var(--border-color)';
                btnFlipH.style.color = rvxOrientation.flipH ? '#38bdf8' : 'var(--text-main)';
                drawRvxSliceCanvas();
            };
        }

        document.getElementById('rvxBtnResetOrient')?.addEventListener('click', () => {
            rvxOrientation = { rotationDeg: 0, flipV: true, flipH: false };
            if (btnFlipV) {
                btnFlipV.style.borderColor = '#38bdf8';
                btnFlipV.style.color = '#38bdf8';
            }
            if (btnFlipH) {
                btnFlipH.style.borderColor = 'var(--border-color)';
                btnFlipH.style.color = 'var(--text-main)';
            }
            drawRvxSliceCanvas();
        });

        // Boutons de Zoom & Molette de déplacement sur la coupe CT
        document.getElementById('rvxBtnZoomIn')?.addEventListener('click', () => {
            setRvxZoomAt(rvxViewZoom * 1.3);
        });
        document.getElementById('rvxBtnZoomOut')?.addEventListener('click', () => {
            setRvxZoomAt(rvxViewZoom / 1.3);
        });
        document.getElementById('rvxBtnZoomReset')?.addEventListener('click', () => {
            setRvxZoomAt(1.0);
        });
        const btnPanMode = document.getElementById('rvxBtnPanMode');
        if (btnPanMode) {
            btnPanMode.onclick = () => {
                rvxPanModeActive = !rvxPanModeActive;
                btnPanMode.classList.toggle('active', rvxPanModeActive);
                btnPanMode.style.borderColor = rvxPanModeActive ? '#38bdf8' : '';
                btnPanMode.style.color = rvxPanModeActive ? '#38bdf8' : '';
                const c = document.getElementById('rvxSliceCanvas');
                if (c) {
                    const isEraserTarget = (rvxDrawSubMode === 'eraser' && ['hepatic_artery', 'portal_vein', 'hepatic_vein', 'all_vessels', 'liver_tumour'].includes(rvxActiveCategory));
                    c.style.cursor = rvxPanModeActive ? 'grab' : (isEraserTarget ? 'none' : 'crosshair');
                }
            };
        }
        document.querySelectorAll('.rvx-pan-step').forEach(btn => {
            btn.addEventListener('click', () => {
                const dx = parseFloat(btn.getAttribute('data-dx')) || 0;
                const dy = parseFloat(btn.getAttribute('data-dy')) || 0;
                rvxViewPanX += dx;
                rvxViewPanY += dy;
                drawRvxSliceCanvas();
            });
        });
        document.getElementById('rvxPanPadCenter')?.addEventListener('click', () => {
            rvxViewPanX = 0.0;
            rvxViewPanY = 0.0;
            drawRvxSliceCanvas();
        });

        // Boutons de Fenêtrage (Abdo / Vasculaire)
        document.querySelectorAll('.rvx-ww-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.rvx-ww-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                rvxWindowing.ww = parseFloat(btn.getAttribute('data-ww'));
                rvxWindowing.wl = parseFloat(btn.getAttribute('data-wl'));
                loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            });
        });

        // Validation des Graines (Artère, Veine Porte, Veine Hépatique) -> Recalcul 3D & affichage immédiat
        const btnValidateSeeds = document.getElementById('rvxBtnValidateSeeds');
        if (btnValidateSeeds) {
            btnValidateSeeds.onclick = async () => {
                if (!currentJobId) {
                    alert("Aucune analyse en cours. Veuillez charger une analyse d'abord.");
                    return;
                }
                const artCount = (rvxSeeds.hepatic_artery || []).length;
                const pvCount = (rvxSeeds.portal_vein || []).length;
                const hvCount = (rvxSeeds.hepatic_vein || []).length;
                if (artCount + pvCount + hvCount === 0) {
                    alert("Placez au moins une graine (Artère, Veine Porte ou Veine Hépatique) sur la coupe CT avant de valider.");
                    return;
                }

                const origHtml = btnValidateSeeds.innerHTML;
                const statusMsg = document.getElementById('medsam2StatusMsg');
                btnValidateSeeds.disabled = true;
                btnValidateSeeds.innerHTML = `<span>⏳</span> Recalcul 3D en cours...`;
                if (statusMsg) {
                    statusMsg.style.color = '#38bdf8';
                    statusMsg.textContent = `⏳ Reconstruction 3D à partir des graines (${artCount} Artère, ${pvCount} Porte, ${hvCount} Veine Hépatique)...`;
                }

                try {
                    const res = await fetch(`/api/job/${currentJobId}/reconstruct-from-seeds`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ seeds: rvxSeeds })
                    });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec de la reconstruction par graines");

                    const recList = d.reconstructed || [];
                    const summaryTxt = recList.length > 0
                        ? recList.map(r => `${r.label} (${r.volume_ml} mL, phase ${r.phase_used})`).join(' • ')
                        : 'Maillages mis à jour';

                    if (statusMsg) {
                        statusMsg.style.color = '#34d399';
                        statusMsg.textContent = `✅ Recalcul 3D terminé (${d.elapsed_seconds || '0.5'}s) : ${summaryTxt}`;
                    }

                    // Afficher immédiatement le résultat mis à jour dans la fenêtre 3D !
                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] }, true);
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    if (statusMsg) {
                        statusMsg.style.color = '#f87171';
                        statusMsg.textContent = `❌ Erreur : ${err.message}`;
                    }
                    alert("Erreur lors du recalcul par graines : " + err.message);
                } finally {
                    btnValidateSeeds.disabled = false;
                    btnValidateSeeds.innerHTML = origHtml;
                }
            };
        }

        // Suggestion Automatique des Graines (Artère, Veine Porte, Veine Hépatique)
        const btnAutoSeeds = document.getElementById('rvxBtnAutoSeeds');
        if (btnAutoSeeds) {
            btnAutoSeeds.onclick = async () => {
                if (!currentJobId) {
                    alert("Aucune analyse en cours.");
                    return;
                }
                const origHtml = btnAutoSeeds.innerHTML;
                btnAutoSeeds.disabled = true;
                btnAutoSeeds.innerHTML = `<span>⏳ Détection...</span>`;

                try {
                    const res = await fetch(`/api/job/${currentJobId}/auto-seeds`);
                    if (!res.ok) throw new Error("Impossible de détecter les graines.");
                    const data = await res.json();

                    let added = 0;
                    ['hepatic_artery', 'portal_vein', 'hepatic_vein'].forEach(cat => {
                        if (data[cat] && Array.isArray(data[cat])) {
                            data[cat].forEach(s => {
                                const exists = (rvxSeeds[cat] || []).some(existing => existing.z === s.z && Math.abs(existing.y - s.y) <= 3 && Math.abs(existing.x - s.x) <= 3);
                                if (!exists) {
                                    rvxSeeds[cat].push({
                                        id: `auto_${cat}_${Date.now()}_${Math.floor(Math.random() * 1000)}`,
                                        z: s.z,
                                        y: s.y,
                                        x: s.x,
                                        category: cat,
                                        label: s.label || `${RVX_CATEGORIES[cat].prefix} auto`,
                                        hu: s.hu ?? null
                                    });
                                    added++;
                                }
                            });
                        }
                    });

                    renderRvxSeedBadges();

                    const firstSeed = (rvxSeeds.hepatic_artery[0] || rvxSeeds.portal_vein[0] || rvxSeeds.hepatic_vein[0]);
                    if (firstSeed) {
                        rvxCurrentSliceZ = firstSeed.z;
                        if (sliderZ) sliderZ.value = rvxCurrentSliceZ;
                        updateRvxSliceLabel();
                        await loadRvxSlice(currentJobId, rvxCurrentSliceZ);
                    } else {
                        drawRvxSliceCanvas();
                    }
                } catch (err) {
                    console.error("Erreur auto-seeds :", err);
                    alert("Erreur lors de la détection automatique : " + err.message);
                } finally {
                    btnAutoSeeds.disabled = false;
                    btnAutoSeeds.innerHTML = origHtml;
                }
            };
        }

        // Effacer Tranche Courante
        document.getElementById('rvxBtnClearCurrentSlice')?.addEventListener('click', () => {
            ['hepatic_artery', 'portal_vein', 'hepatic_vein'].forEach(cat => {
                rvxSeeds[cat] = (rvxSeeds[cat] || []).filter(s => s.z !== rvxCurrentSliceZ);
            });
            renderRvxSeedBadges();
            drawRvxSliceCanvas();
        });

        // Effacer Toutes les Graines
        document.getElementById('rvxBtnClearAllSeeds')?.addEventListener('click', () => {
            rvxSeeds = { hepatic_artery: [], portal_vein: [], hepatic_vein: [] };
            renderRvxSeedBadges();
            drawRvxSliceCanvas();
        });

        // Contrôles Plan MPR (Axial / Coronal / Sagittal) & Épaisseur MIP
        document.querySelectorAll('.rvx-mpr-plane-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const newPlane = btn.getAttribute('data-plane') || 'axial';
                if (newPlane === rvxActivePlane) return;
                rvxActivePlane = newPlane;
                document.querySelectorAll('.rvx-mpr-plane-btn').forEach(b => b.classList.toggle('active', b === btn));

                // En Coronal et Sagittal, render_mpr_slice met déjà le Crânial en haut (flipud) :
                // il ne faut donc PAS ré-inverser verticalement (flipV = false) !
                rvxOrientation.flipV = (newPlane === 'axial');
                if (btnFlipV) {
                    btnFlipV.style.borderColor = rvxOrientation.flipV ? '#38bdf8' : 'var(--border-color)';
                    btnFlipV.style.color = rvxOrientation.flipV ? '#38bdf8' : 'var(--text-main)';
                }

                // Réinitialiser les tracés manuels & zoom lors du changement de plan
                rvxManualSlices = {};
                rvxActivePolyPoints = [];
                updateManualVesselUI();
                setRvxZoomAt(1.0);

                if (newPlane === 'coronal') {
                    rvxMaxSliceZ = Math.max(0, (rvxMprDims.y || 512) - 1);
                } else if (newPlane === 'sagittal') {
                    rvxMaxSliceZ = Math.max(0, (rvxMprDims.x || 512) - 1);
                } else {
                    rvxMaxSliceZ = Math.max(0, (rvxMprDims.z || 567) - 1);
                }
                rvxCurrentSliceZ = Math.round(rvxMaxSliceZ / 2);
                if (sliderZ) {
                    sliderZ.max = rvxMaxSliceZ;
                    sliderZ.value = rvxCurrentSliceZ;
                }
                updateRvxSliceLabel();
                if (currentJobId) loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            });
        });

        const mipSelect = document.getElementById('rvxMipThicknessSelect');
        if (mipSelect) {
            mipSelect.addEventListener('change', () => {
                rvxMipThicknessMm = parseFloat(mipSelect.value) || 0;
                if (currentJobId) loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            });
        }

        // Sélecteur manuel de Phase (Artérielle / Portale / Tardive) comme dans l'Onglet 3
        document.querySelectorAll('.rvx-phase-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const ph = btn.getAttribute('data-phase') || 'portal';
                rvxActivePhase = ph;
                document.querySelectorAll('.rvx-phase-btn').forEach(b => b.classList.toggle('active', b === btn));
                if (currentJobId) loadRvxSlice(currentJobId, rvxCurrentSliceZ);
            });
        });

        // Contrôles Pinceau & Contour Manuel (style 3D Slicer Paint / Draw)
        document.querySelectorAll('.vessel-draw-mode-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const dm = btn.getAttribute('data-draw-mode') || 'seed';
                rvxDrawSubMode = dm;
                document.querySelectorAll('.vessel-draw-mode-btn').forEach(b => {
                    b.classList.toggle('active', b === btn);
                });
                updateManualVesselUI();
                setCtToolMode(rvxActiveCategory);
                drawRvxSliceCanvas();
            });
        });

        const brushSlider = document.getElementById('vesselBrushSize');
        const brushLbl = document.getElementById('vesselBrushSizeLbl');
        if (brushSlider && brushLbl) {
            brushSlider.oninput = () => {
                rvxBrushRadiusPx = parseInt(brushSlider.value, 10) || 6;
                brushLbl.textContent = `${rvxBrushRadiusPx} px`;
                drawRvxSliceCanvas();
            };
        }

        document.getElementById('btnUndoManualVessel')?.addEventListener('click', () => {
            if (rvxActivePolyPoints.length > 0) {
                rvxActivePolyPoints = [];
            } else {
                const sl = rvxManualSlices[rvxCurrentSliceZ];
                if (sl) {
                    if (rvxDrawSubMode === 'polygon' && sl.polygons && sl.polygons.length > 0) {
                        sl.polygons.pop();
                    } else if (sl.strokes && sl.strokes.length > 0) {
                        sl.strokes.pop();
                    } else if (sl.polygons && sl.polygons.length > 0) {
                        sl.polygons.pop();
                    }
                }
            }
            updateManualVesselUI();
            drawRvxSliceCanvas();
        });

        document.getElementById('btnClearManualVessel')?.addEventListener('click', () => {
            rvxManualSlices = {};
            rvxActiveBrushStroke = null;
            rvxActivePolyPoints = [];
            updateManualVesselUI();
            drawRvxSliceCanvas();
        });

        const btnApplyManualVessel = document.getElementById('btnApplyManualVessel');
        if (btnApplyManualVessel) {
            btnApplyManualVessel.onclick = async () => {
                if (!currentJobId) return;
                if (!['hepatic_artery', 'portal_vein', 'hepatic_vein', 'all_vessels', 'liver_tumour'].includes(rvxActiveCategory)) return;

                // Fermer automatiquement un polygone en cours si >= 3 points
                if (rvxActivePolyPoints.length >= 3) {
                    if (!rvxManualSlices[rvxCurrentSliceZ]) {
                        rvxManualSlices[rvxCurrentSliceZ] = { strokes: [], polygons: [] };
                    }
                    rvxManualSlices[rvxCurrentSliceZ].polygons.push(rvxActivePolyPoints.slice());
                    rvxActivePolyPoints = [];
                }

                const slicesPayload = Object.entries(rvxManualSlices)
                    .map(([zKey, data]) => ({
                        z: parseInt(zKey, 10),
                        plane: rvxActivePlane,
                        phase: rvxActivePhase,
                        index: parseInt(zKey, 10),
                        thickness_mm: rvxMipThicknessMm,
                        img_w: 512,
                        img_h: 512,
                        strokes: data.strokes || [],
                        polygons: data.polygons || []
                    }))
                    .filter(s => s.strokes.length > 0 || s.polygons.length > 0);

                if (slicesPayload.length === 0) {
                    alert("Coloriez ou entourez d'abord le vaisseau sur la coupe MPR/MIP avant de valider.");
                    return;
                }

                const appendChk = document.getElementById('vesselManualAppendChk');
                const appendExisting = appendChk ? appendChk.checked : true;
                const isEraserMode = (rvxDrawSubMode === 'eraser');
                const origHtml = btnApplyManualVessel.innerHTML;
                const statusMsg = document.getElementById('medsam2StatusMsg');
                const useMprMip = (rvxActivePlane !== 'axial' || rvxMipThicknessMm > 0);
                btnApplyManualVessel.disabled = true;
                btnApplyManualVessel.innerHTML = isEraserMode ? `<span>⏳</span> Gommage 3D en cours...` : `<span>⏳</span> Génération 3D en cours...`;
                if (statusMsg) {
                    statusMsg.style.color = isEraserMode ? '#fca5a5' : '#38bdf8';
                    statusMsg.textContent = isEraserMode
                        ? `⏳ Suppression des zones gommées en 3D (${slicesPayload.length} coupe(s))...`
                        : (useMprMip
                            ? `⏳ Projection 3D depuis MIP ${rvxActivePlane} (${rvxMipThicknessMm} mm) sur ${slicesPayload.length} vue(s)...`
                            : `⏳ Conversion du dessin manuel (${slicesPayload.length} coupe(s)) en maillage 3D...`);
                }

                try {
                    const endpoint = isEraserMode
                        ? `/api/job/${currentJobId}/erase-mpr-mip-3d`
                        : (useMprMip ? `/api/job/${currentJobId}/paint-mpr-mip-3d` : `/api/job/${currentJobId}/paint-vessel-3d`);
                    const bodyObj = isEraserMode
                        ? {
                            category: rvxActiveCategory,
                            slabs: slicesPayload
                        }
                        : (useMprMip
                            ? {
                                category: rvxActiveCategory,
                                slabs: slicesPayload,
                                append_existing: appendExisting
                            }
                            : {
                                category: rvxActiveCategory,
                                slices: slicesPayload,
                                append_existing: appendExisting,
                                interpolate_between_slices: true
                            });

                    const res = await fetch(endpoint, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(bodyObj)
                    });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Échec de l'opération 3D");

                    const infoRes = d.erased || d.painted_mip || d.painted || {};
                    if (statusMsg) {
                        statusMsg.style.color = '#34d399';
                        statusMsg.textContent = isEraserMode
                            ? `🧹 ${infoRes.label || 'Vaisseau'} : ${infoRes.removed_triangles ?? 0} facettes gommées en 3D !`
                            : `✅ ${infoRes.label || 'Vaisseau'} mis à jour en 3D (${infoRes.volume_ml ?? 0} mL) !`;
                    }
                    rvxManualSlices = {};
                    rvxActivePolyPoints = [];
                    updateManualVesselUI();
                    drawRvxSliceCanvas();

                    await loadTab3VesselsMeshes(currentJobId, { has_vessels: true, vessels: d.vessels || [] }, true);
                    if (typeof load3DModel === 'function') load3DModel(currentJobId).catch(() => {});
                } catch (err) {
                    if (statusMsg) {
                        statusMsg.style.color = '#f87171';
                        statusMsg.textContent = `❌ ${err.message}`;
                    }
                    alert("Erreur dessin manuel 3D : " + err.message);
                } finally {
                    btnApplyManualVessel.disabled = false;
                    btnApplyManualVessel.innerHTML = origHtml;
                }
            };
        }
    }

    async function initRvxSliceViewer(jobId) {
        if (!jobId) return;
        currentJobId = jobId;

        try {
            // Récupérer les métadonnées volumétriques (Z, Y, X)
            const res = await fetch(`/api/mpr/${jobId}/metadata`);
            if (res.ok) {
                const meta = await res.json();
                if (meta && meta.dimensions) {
                    rvxMprDims = {
                        z: meta.dimensions.z || 567,
                        y: meta.dimensions.y || 512,
                        x: meta.dimensions.x || 512
                    };
                    rvxMaxSliceZ = Math.max(0, (rvxActivePlane === 'coronal' ? rvxMprDims.y : (rvxActivePlane === 'sagittal' ? rvxMprDims.x : rvxMprDims.z)) - 1);
                    const slider = document.getElementById('rvxSliderSliceZ');
                    if (slider) {
                        slider.max = rvxMaxSliceZ;
                        slider.min = 0;
                        if (rvxCurrentSliceZ > rvxMaxSliceZ) {
                            rvxCurrentSliceZ = Math.round(rvxMaxSliceZ / 2);
                        }
                        slider.value = rvxCurrentSliceZ;
                    }
                }
            }
        } catch (e) {
            console.warn("Métadonnées MPR non disponibles, utilisation des valeurs par défaut:", e);
        }

        updateRvxSliceLabel();
        renderRvxSeedBadges();
        await loadRvxSlice(jobId, rvxCurrentSliceZ);

        if (!rvxViewerInitialized) {
            setupRvxViewerControls();
            setupRvxCanvasEvents();
            rvxViewerInitialized = true;
        }
    }

    // --- Gestion de la Rotation & de l'Orientation des Coupes Axiales Scanner (CT / DICOM) ---
    let sliceRotationDeg = 0;
    let sliceFlipV = false;
    let sliceFlipH = false;
    let currentSlicesList = [];
    let currentSliceJobId = null;

    // État du Modal Visionneuse Loupe
    let modalActiveIndex = 0;
    let modalZoomScale = 1.0;
    let modalPanX = 0;
    let modalPanY = 0;
    let modalIsDragging = false;
    let modalDragStartX = 0;
    let modalDragStartY = 0;

    function getSliceTransformString() {
        return `rotate(${sliceRotationDeg}deg) scale(${sliceFlipH ? -1 : 1}, ${sliceFlipV ? -1 : 1})`;
    }

    function updateSliceGalleryTransforms() {
        const transformStr = getSliceTransformString();
        document.querySelectorAll('#sliceGallery .slice-item img').forEach(img => {
            img.style.transform = transformStr;
        });

        const lblActiveOrientation = document.getElementById('lblActiveOrientation');
        if (lblActiveOrientation) {
            let parts = [];
            const deg = (sliceRotationDeg % 360 + 360) % 360;
            if (deg !== 0) parts.push(`${deg}°`);
            if (sliceFlipV) parts.push(`Inversion Axiale Haut/Bas`);
            if (sliceFlipH) parts.push(`Miroir D/G`);
            lblActiveOrientation.textContent = parts.length > 0 ? parts.join(' • ') : `0° (Normale radiologique)`;
        }
    }

    function updateCompassMarkers() {
        const topEl = document.getElementById('compassTop');
        const bottomEl = document.getElementById('compassBottom');
        const leftEl = document.getElementById('compassLeft');
        const rightEl = document.getElementById('compassRight');

        if (!topEl || !bottomEl || !leftEl || !rightEl) return;

        // Base : Haut = A (Antérieur), Bas = P (Postérieur), Gauche = D (Droit), Droite = G (Gauche)
        let top = 'A (Antérieur)';
        let bottom = 'P (Postérieur)';
        let left = 'D (Droit)';
        let right = 'G (Gauche)';

        if (sliceFlipV) {
            [top, bottom] = [bottom, top];
        }
        if (sliceFlipH) {
            [left, right] = [right, left];
        }

        const deg = (sliceRotationDeg % 360 + 360) % 360;
        if (deg === 90) {
            const oldTop = top, oldRight = right, oldBottom = bottom, oldLeft = left;
            top = oldLeft;
            right = oldTop;
            bottom = oldRight;
            left = oldBottom;
        } else if (deg === 180) {
            [top, bottom] = [bottom, top];
            [left, right] = [right, left];
        } else if (deg === 270) {
            const oldTop = top, oldRight = right, oldBottom = bottom, oldLeft = left;
            top = oldRight;
            left = oldTop;
            bottom = oldLeft;
            right = oldBottom;
        }

        topEl.textContent = top;
        bottomEl.textContent = bottom;
        leftEl.textContent = left;
        rightEl.textContent = right;
    }

    // Initialisation des écouteurs de la barre d'outils des coupes
    function setupSliceToolbar() {
        document.getElementById('btnRotateSliceCW')?.addEventListener('click', () => {
            sliceRotationDeg = (sliceRotationDeg + 90) % 360;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });

        document.getElementById('btnRotateSliceCCW')?.addEventListener('click', () => {
            sliceRotationDeg = (sliceRotationDeg - 90 + 360) % 360;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });

        document.getElementById('btnFlipSliceV')?.addEventListener('click', () => {
            sliceFlipV = !sliceFlipV;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });

        document.getElementById('btnFlipSliceH')?.addEventListener('click', () => {
            sliceFlipH = !sliceFlipH;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });

        document.getElementById('btnResetSliceOrientation')?.addEventListener('click', () => {
            sliceRotationDeg = 0;
            sliceFlipV = false;
            sliceFlipH = false;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });

        document.getElementById('btnSaveSliceOrientation')?.addEventListener('click', async () => {
            if (!currentJobId) {
                alert("Aucune analyse active.");
                return;
            }

            const btn = document.getElementById('btnSaveSliceOrientation');
            const origText = btn.innerHTML;
            btn.disabled = true;
            btn.innerHTML = `⏳ Sauvegarde...`;

            try {
                const res = await fetch(`/api/job/${currentJobId}/rotate-slices`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        action: 'custom',
                        angle: sliceRotationDeg,
                        flip_v: sliceFlipV,
                        flip_h: sliceFlipH
                    })
                });

                if (!res.ok) throw new Error("Erreur de sauvegarde de l'orientation.");
                const data = await res.json();

                // Réinitialiser les transformations CSS puisque l'image est maintenant réorientée sur disque
                sliceRotationDeg = 0;
                sliceFlipV = false;
                sliceFlipH = false;
                updateSliceGalleryTransforms();

                // Forcer le rechargement des images dans la galerie et le modal avec cache buster
                const cacheBuster = `?t=${data.timestamp || Date.now()}`;
                document.querySelectorAll('#sliceGallery .slice-item img').forEach(img => {
                    const srcBase = img.src.split('?')[0];
                    img.src = srcBase + cacheBuster;
                });

                const modalImg = document.getElementById('modalSliceImg');
                if (modalImg && modalImg.src) {
                    const srcBase = modalImg.src.split('?')[0];
                    modalImg.src = srcBase + cacheBuster;
                }

                btn.innerHTML = `✓ Enregistré !`;
                setTimeout(() => {
                    btn.innerHTML = origText;
                    btn.disabled = false;
                }, 2000);
            } catch (err) {
                alert(`Erreur : ${err.message}`);
                btn.innerHTML = origText;
                btn.disabled = false;
            }
        });

        setupSliceModalEvents();
    }

    // Galerie des coupes axiales
    function renderSliceGallery(jobId, slices) {
        currentSliceJobId = jobId;
        currentSlicesList = slices || [];
        sliceGallery.innerHTML = '';

        if (!slices || slices.length === 0) {
            sliceGallery.innerHTML = `<div style="grid-column:1/-1;color:var(--text-dim);padding:2rem;text-align:center;">Aucun aperçu de coupe disponible.</div>`;
            return;
        }

        slices.forEach((sl, idx) => {
            const item = document.createElement('div');
            item.className = 'slice-item';
            item.style.cursor = 'pointer';
            item.title = `Cliquer pour agrandir la Coupe ${sl.label} (Z: ${sl.slice_index})`;
            item.innerHTML = `
                <div style="overflow:hidden;background:#000;display:flex;align-items:center;justify-content:center;position:relative;">
                    <img class="slice-item-img" src="/api/files/${jobId}/${sl.filename}" alt="${sl.label}" style="transform:${getSliceTransformString()};">
                    <span style="position:absolute;top:6px;right:6px;background:rgba(15,23,42,0.85);color:#38bdf8;padding:2px 6px;border-radius:3px;font-size:0.68rem;font-weight:700;">🔍 Agrandir</span>
                </div>
                <div class="slice-label">Coupe ${sl.label} (Z: ${sl.slice_index})</div>
            `;

            item.addEventListener('click', () => {
                openSliceModal(idx);
            });

            sliceGallery.appendChild(item);
        });

        updateSliceGalleryTransforms();
    }

    // Modal Visionneuse de Coupes Agrandie
    function openSliceModal(index) {
        if (!currentSlicesList || currentSlicesList.length === 0) return;
        modalActiveIndex = (index + currentSlicesList.length) % currentSlicesList.length;

        const sl = currentSlicesList[modalActiveIndex];
        const modal = document.getElementById('sliceViewerModal');
        const modalImg = document.getElementById('modalSliceImg');
        const modalTitle = document.getElementById('sliceModalTitle');
        const modalSub = document.getElementById('sliceModalSub');

        if (modalTitle) modalTitle.textContent = `Coupe Axiale ${sl.label} • Index Z: ${sl.slice_index}`;
        if (modalSub) modalSub.textContent = `Fichier: ${sl.filename} • Fenêtrage Abdominal (Centre: 40 HU, Largeur: 400 HU)`;
        
        modalZoomScale = 1.0;
        modalPanX = 0;
        modalPanY = 0;

        if (modalImg) {
            modalImg.src = `/api/files/${currentSliceJobId}/${sl.filename}`;
        }

        updateModalViewTransform();
        if (modal) modal.style.display = 'flex';
    }

    function closeSliceModal() {
        const modal = document.getElementById('sliceViewerModal');
        if (modal) modal.style.display = 'none';
    }

    function updateModalViewTransform() {
        const wrapper = document.getElementById('sliceCanvasWrapper');
        if (wrapper) {
            wrapper.style.transform = `translate(${modalPanX}px, ${modalPanY}px) scale(${modalZoomScale}) rotate(${sliceRotationDeg}deg) scale(${sliceFlipH ? -1 : 1}, ${sliceFlipV ? -1 : 1})`;
        }
        updateCompassMarkers();
    }

    function setupSliceModalEvents() {
        const modal = document.getElementById('sliceViewerModal');
        const backdrop = document.getElementById('sliceModalBackdrop');
        const btnClose = document.getElementById('modalBtnClose');
        const btnPrev = document.getElementById('modalBtnPrev');
        const btnNext = document.getElementById('modalBtnNext');
        const viewport = document.getElementById('sliceModalViewport');

        backdrop?.addEventListener('click', closeSliceModal);
        btnClose?.addEventListener('click', closeSliceModal);

        btnPrev?.addEventListener('click', () => {
            if (currentSlicesList.length > 0) {
                openSliceModal(modalActiveIndex - 1);
            }
        });

        btnNext?.addEventListener('click', () => {
            if (currentSlicesList.length > 0) {
                openSliceModal(modalActiveIndex + 1);
            }
        });

        // Zoom boutons
        document.getElementById('modalBtnZoomIn')?.addEventListener('click', () => {
            modalZoomScale = Math.min(modalZoomScale * 1.25, 4.0);
            updateModalViewTransform();
        });
        document.getElementById('modalBtnZoomOut')?.addEventListener('click', () => {
            modalZoomScale = Math.max(modalZoomScale / 1.25, 0.5);
            updateModalViewTransform();
        });
        document.getElementById('modalBtnZoomReset')?.addEventListener('click', () => {
            modalZoomScale = 1.0;
            modalPanX = 0;
            modalPanY = 0;
            updateModalViewTransform();
        });

        // Rotation boutons dans le modal
        document.getElementById('modalBtnRotateCW')?.addEventListener('click', () => {
            sliceRotationDeg = (sliceRotationDeg + 90) % 360;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });
        document.getElementById('modalBtnRotateCCW')?.addEventListener('click', () => {
            sliceRotationDeg = (sliceRotationDeg - 90 + 360) % 360;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });
        document.getElementById('modalBtnFlipV')?.addEventListener('click', () => {
            sliceFlipV = !sliceFlipV;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });
        document.getElementById('modalBtnFlipH')?.addEventListener('click', () => {
            sliceFlipH = !sliceFlipH;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });
        document.getElementById('modalBtnReset')?.addEventListener('click', () => {
            sliceRotationDeg = 0;
            sliceFlipV = false;
            sliceFlipH = false;
            modalZoomScale = 1.0;
            modalPanX = 0;
            modalPanY = 0;
            updateSliceGalleryTransforms();
            updateModalViewTransform();
        });

        // Téléchargement de l'image orientée
        document.getElementById('modalBtnDownload')?.addEventListener('click', () => {
            const sl = currentSlicesList[modalActiveIndex];
            const modalImg = document.getElementById('modalSliceImg');
            if (!sl || !modalImg) return;

            const canvas = document.createElement('canvas');
            const ctx = canvas.getContext('2d');
            const w = modalImg.naturalWidth || 512;
            const h = modalImg.naturalHeight || 512;
            canvas.width = w;
            canvas.height = h;

            ctx.save();
            ctx.translate(w / 2, h / 2);
            ctx.rotate((sliceRotationDeg * Math.PI) / 180);
            ctx.scale(sliceFlipH ? -1 : 1, sliceFlipV ? -1 : 1);
            ctx.drawImage(modalImg, -w / 2, -h / 2, w, h);
            ctx.restore();

            const link = document.createElement('a');
            link.download = `coupe_${sl.label.toLowerCase()}_orientee.png`;
            link.href = canvas.toDataURL('image/png');
            link.click();
        });

        // Navigation clavier & raccourcis
        window.addEventListener('keydown', (e) => {
            if (!modal || modal.style.display !== 'flex') return;
            if (e.key === 'Escape') closeSliceModal();
            else if (e.key === 'ArrowLeft') openSliceModal(modalActiveIndex - 1);
            else if (e.key === 'ArrowRight') openSliceModal(modalActiveIndex + 1);
            else if (e.key === 'r' || e.key === 'R') {
                sliceRotationDeg = (sliceRotationDeg + 90) % 360;
                updateSliceGalleryTransforms();
                updateModalViewTransform();
            } else if (e.key === 'v' || e.key === 'V') {
                sliceFlipV = !sliceFlipV;
                updateSliceGalleryTransforms();
                updateModalViewTransform();
            } else if (e.key === 'h' || e.key === 'H') {
                sliceFlipH = !sliceFlipH;
                updateSliceGalleryTransforms();
                updateModalViewTransform();
            }
        });

        // Zoom à la molette sur le viewport
        viewport?.addEventListener('wheel', (e) => {
            e.preventDefault();
            const delta = e.deltaY < 0 ? 1.15 : 0.85;
            modalZoomScale = Math.max(0.4, Math.min(5.0, modalZoomScale * delta));
            updateModalViewTransform();
        }, { passive: false });

        // Pan par glisser-déposer sur le viewport
        viewport?.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            modalIsDragging = true;
            modalDragStartX = e.clientX - modalPanX;
            modalDragStartY = e.clientY - modalPanY;
            viewport.style.cursor = 'grabbing';
        });

        window.addEventListener('mousemove', (e) => {
            if (!modalIsDragging) return;
            modalPanX = e.clientX - modalDragStartX;
            modalPanY = e.clientY - modalDragStartY;
            updateModalViewTransform();
        });

        window.addEventListener('mouseup', () => {
            if (modalIsDragging) {
                modalIsDragging = false;
                if (viewport) viewport.style.cursor = 'default';
            }
        });
    }

    // Tableaux de métadonnées
    function renderMetadataTables(result) {
        if (!result) return;
        const p = result.patient_info || {};
        patientDetailsTable.innerHTML = `
            <tr><th>Nom du Patient</th><td>${p.patient_name || 'Anonyme'}</td></tr>
            <tr><th>Identifiant (ID)</th><td>${p.patient_id || '--'}</td></tr>
            <tr><th>Date de l'examen</th><td>${p.study_date || '--'}</td></tr>
            <tr><th>Sexe / Âge</th><td>${p.patient_sex || '--'} / ${p.patient_age || '--'}</td></tr>
            <tr><th>Modalité</th><td>${p.modality || 'CT (Scanner)'}</td></tr>
        `;

        const acq = result.acquisition_info || {};
        const spacingStr = acq.spacing_mm ? acq.spacing_mm.join(' × ') + ' mm' : '--';
        acquisitionDetailsTable.innerHTML = `
            <tr><th>Épaisseur de coupe</th><td>${acq.slice_thickness_mm ? acq.slice_thickness_mm + ' mm' : '--'}</td></tr>
            <tr><th>Espacement Voxel (X×Y×Z)</th><td>${spacingStr}</td></tr>
            <tr><th>Nombre total de coupes</th><td>${acq.total_slices || '--'}</td></tr>
            <tr><th>Constructeur / Modèle</th><td>${p.manufacturer || ''} ${p.model_name || ''}</td></tr>
            <tr><th>Tension tube (kVp)</th><td>${p.kvp ? p.kvp + ' kV' : '--'}</td></tr>
        `;
    }

    // --- Historique des Analyses ---
    async function loadHistory() {
        try {
            const res = await fetch('/api/history');
            const data = await res.json();
            const history = data.history || [];

            historyTableBody.innerHTML = '';
            if (history.length === 0) {
                historyTableBody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--text-dim);padding:2rem;">Aucune analyse enregistrée.</td></tr>`;
                return;
            }

            history.forEach(item => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${item.patient_name}</strong></td>
                    <td>${item.patient_id || '--'}</td>
                    <td>${item.timestamp}</td>
                    <td><span class="badge ${item.fast_mode ? 'badge-warning' : 'badge-success'}">${item.fast_mode ? 'Rapide (3mm)' : 'HD (1.5mm)'}</span></td>
                    <td><strong>${item.liver_volume_cm3 ? item.liver_volume_cm3.toLocaleString('fr-FR') + ' cm³' : '--'}</strong></td>
                    <td>${item.elapsed_seconds ? item.elapsed_seconds + ' s' : '--'}</td>
                    <td>
                        <div style="display: flex; gap: 0.35rem; justify-content: flex-end;">
                            <button class="btn btn-secondary btn-sm" onclick="window.viewHistoryJob('${item.job_id}')" title="Ouvrir la volumétrie 3D et le bilan">
                                📊 Ouvrir
                            </button>
                            <a class="btn btn-secondary btn-sm" href="/mpr-viewer/${item.job_id}" target="_blank" title="Ouvrir les reconstructions MPR & MIP dans une nouvelle fenêtre" style="border-color: #38bdf8; color: #38bdf8;">
                                🩻 MPR
                            </a>
                        </div>
                    </td>
                `;
                historyTableBody.appendChild(tr);
            });

            // Précharger silencieusement la dernière analyse en mémoire si aucune n'est active
            if (!currentJobId && history.length > 0 && history[0].job_id) {
                fetchAndDisplayResults(history[0].job_id, { switchTab: false });
            }
        } catch (e) {
            console.error("Erreur chargement historique :", e);
        }
    }

    window.viewHistoryJob = (jobId) => {
        fetchAndDisplayResults(jobId);
    };

    // ========================================================
    // GESTION DU MODAL MISES À JOUR 3D SLICER & EXTENSIONS
    // ========================================================
    function setupSlicerUpdatesModal() {
        const btnCheck = document.getElementById('btnCheckSlicerUpdates');
        const modal = document.getElementById('slicerUpdatesModal');
        const backdrop = document.getElementById('slicerUpdatesBackdrop');
        const btnClose = document.getElementById('slicerUpdatesBtnClose');
        const btnRefresh = document.getElementById('btnRefreshSlicerUpdates');
        const btnOpenExtensions = document.getElementById('btnOpenSlicerExtensionsManager');
        const bannerTitle = document.getElementById('slicerCoreStatusTitle');
        const bannerDesc = document.getElementById('slicerCoreStatusDesc');
        const bannerBadge = document.getElementById('slicerCoreStatusBadge');
        const bannerBox = document.getElementById('slicerCoreStatusBanner');
        const tbody = document.getElementById('slicerExtensionsTableBody');
        const dlBtn = document.getElementById('btnDownloadSlicerRelease');

        function openModal() {
            if (modal) modal.style.display = 'flex';
            checkUpdates();
        }

        function closeModal() {
            if (modal) modal.style.display = 'none';
        }

        if (btnCheck) btnCheck.onclick = openModal;
        if (btnClose) btnClose.onclick = closeModal;
        if (backdrop) backdrop.onclick = closeModal;
        if (btnRefresh) btnRefresh.onclick = checkUpdates;

        if (btnOpenExtensions) {
            btnOpenExtensions.onclick = async () => {
                btnOpenExtensions.disabled = true;
                btnOpenExtensions.innerHTML = `<span>⏳</span> Ouverture...`;
                try {
                    const res = await fetch('/api/slicer/open-extensions-manager', { method: 'POST' });
                    const d = await res.json();
                    if (!res.ok) throw new Error(d.detail || "Impossible d'ouvrir Slicer");
                    alert("3D Slicer a été ouvert sur le Gestionnaire d'Extensions.");
                } catch (e) {
                    alert("Erreur ouverture 3D Slicer : " + e.message);
                } finally {
                    btnOpenExtensions.disabled = false;
                    btnOpenExtensions.innerHTML = `<span>🚀</span> Gestionnaire d'Extensions dans Slicer`;
                }
            };
        }

        async function checkUpdates() {
            if (bannerTitle) bannerTitle.textContent = "Interrogation des serveurs 3D Slicer & GitHub...";
            if (bannerDesc) bannerDesc.textContent = "Vérification des versions locales et en ligne...";
            if (bannerBadge) {
                bannerBadge.className = "badge badge-info";
                bannerBadge.textContent = "Vérification...";
            }
            if (tbody) {
                tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-dim); padding: 1rem;">Chargement des données en cours...</td></tr>`;
            }

            try {
                const res = await fetch('/api/slicer/check-updates');
                const data = await res.json();
                if (!res.ok) throw new Error(data.detail || "Erreur de vérification");

                const locVer = data.local_version || "5.6.2";
                const latest = data.latest_slicer || {};
                const latVer = latest.version || "5.8.0";
                const isUpdate = latest.update_available;

                if (dlBtn && latest.html_url) {
                    dlBtn.href = latest.html_url;
                }

                if (isUpdate) {
                    if (bannerTitle) bannerTitle.textContent = `⚠️ Mise à jour 3D Slicer disponible : v${latVer}`;
                    if (bannerDesc) bannerDesc.textContent = `Votre version installée est v${locVer}. La nouvelle version officielle v${latVer} apporte des améliorations de performance et de compatibilité.`;
                    if (bannerBadge) {
                        bannerBadge.className = "badge badge-warning";
                        bannerBadge.textContent = `v${latVer} Disponible`;
                    }
                    if (bannerBox) {
                        bannerBox.style.background = "rgba(245, 158, 11, 0.12)";
                        bannerBox.style.borderColor = "rgba(245, 158, 11, 0.4)";
                    }
                } else {
                    if (bannerTitle) bannerTitle.textContent = `✅ 3D Slicer est à jour (v${locVer})`;
                    if (bannerDesc) bannerDesc.textContent = `Votre installation locale correspond à la dernière version disponible.`;
                    if (bannerBadge) {
                        bannerBadge.className = "badge badge-success";
                        bannerBadge.textContent = `À jour (v${locVer})`;
                    }
                    if (bannerBox) {
                        bannerBox.style.background = "rgba(16, 185, 129, 0.1)";
                        bannerBox.style.borderColor = "rgba(16, 185, 129, 0.35)";
                    }
                }

                // Table des extensions
                if (tbody && data.extensions && data.extensions.length) {
                    tbody.innerHTML = '';
                    data.extensions.forEach(ext => {
                        const tr = document.createElement('tr');
                        tr.innerHTML = `
                            <td>
                                <strong>${ext.title || ext.name}</strong>
                                <div style="font-size: 0.72rem; color: var(--text-dim);">${ext.category || ''}</div>
                            </td>
                            <td style="max-width: 320px; font-size: 0.75rem; color: #94a3b8; line-height: 1.35;">
                                ${ext.description || '--'}
                            </td>
                            <td>
                                <span style="font-size: 0.78rem; font-family: monospace; color: #fff;">${ext.current_version || '--'}</span>
                            </td>
                            <td>
                                <span class="badge ${ext.status_badge || 'badge-success'}">${ext.status || 'Opérationnel'}</span>
                            </td>
                        `;
                        tbody.appendChild(tr);
                    });
                }
            } catch (err) {
                if (bannerTitle) bannerTitle.textContent = "Erreur lors de la vérification";
                if (bannerDesc) bannerDesc.textContent = err.message;
                if (bannerBadge) {
                    bannerBadge.className = "badge badge-danger";
                    bannerBadge.textContent = "Erreur";
                }
            }
        }
    }

    // ========================================================
    // MODAL CONTRÔLE VISUEL & VALIDATION AVANT IMPRESSION PDF
    // ========================================================
    function openPdfPreviewModal(jobId, result) {
        const modal = document.getElementById('pdfPreviewModal');
        const grid = document.getElementById('pdfModalSlicesGrid');
        const btnOpenDirect = document.getElementById('pdfPreviewBtnOpenDirect');
        const statusMsg = document.getElementById('pdfModalStatusMsg');

        if (!modal || !grid) {
            window.open(`/api/report/${jobId}`, '_blank');
            return;
        }

        if (btnOpenDirect) {
            btnOpenDirect.href = `/api/report/${jobId}`;
        }
        if (statusMsg) statusMsg.textContent = '';

        const slices = (result && result.slice_previews) || currentSlicesList || [];
        const ts = Date.now();
        grid.innerHTML = '';

        if (slices.length === 0) {
            grid.innerHTML = `<div style="grid-column:1/-1;text-align:center;color:var(--text-dim);padding:2rem;">Aucune coupe axiale disponible pour ce rapport.</div>`;
        } else {
            slices.forEach(sl => {
                const card = document.createElement('div');
                card.style.cssText = 'background:rgba(15,23,42,0.85);border:1px solid var(--border-color);border-radius:8px;overflow:hidden;text-align:center;';
                card.innerHTML = `
                    <div style="display:flex;justify-content:space-between;padding:0.3rem 0.6rem;background:rgba(56,189,248,0.12);font-size:0.72rem;font-weight:700;color:#38bdf8;border-bottom:1px solid rgba(56,189,248,0.2);">
                        <span>▲ HAUT : Antérieur (Paroi)</span>
                        <span>D ◀ ▶ G</span>
                    </div>
                    <img class="pdf-preview-slice-img" data-filename="${sl.filename}" src="/api/files/${jobId}/${sl.filename}?t=${ts}" alt="Coupe ${sl.label}" style="width:100%;height:auto;display:block;background:#000;">
                    <div style="padding:0.25rem 0.6rem;background:rgba(56,189,248,0.08);font-size:0.72rem;font-weight:700;color:#94a3b8;border-top:1px solid rgba(255,255,255,0.08);">
                        ▼ BAS : Postérieur (Rachis / Table)
                    </div>
                    <div style="padding:0.45rem;font-size:0.78rem;font-weight:600;color:#fff;background:rgba(0,0,0,0.3);">
                        Coupe ${sl.label} (Z: ${sl.slice_index})
                    </div>
                `;
                grid.appendChild(card);
            });
        }

        modal.style.display = 'flex';
    }

    function setupPdfPreviewModal() {
        const modal = document.getElementById('pdfPreviewModal');
        const backdrop = document.getElementById('pdfPreviewBackdrop');
        const btnClose = document.getElementById('pdfPreviewBtnClose');
        const btnCancel = document.getElementById('pdfPreviewBtnCancel');
        const btnOpenDirect = document.getElementById('pdfPreviewBtnOpenDirect');
        const statusMsg = document.getElementById('pdfModalStatusMsg');

        const closePdfModal = () => {
            if (modal) modal.style.display = 'none';
        };

        if (backdrop) backdrop.onclick = closePdfModal;
        if (btnClose) btnClose.onclick = closePdfModal;
        if (btnCancel) btnCancel.onclick = closePdfModal;
        if (btnOpenDirect) {
            btnOpenDirect.addEventListener('click', () => {
                setTimeout(closePdfModal, 250);
            });
        }

        const applyPdfSliceAction = async (action, labelMsg) => {
            if (!currentJobId) return;
            if (statusMsg) {
                statusMsg.style.color = '#38bdf8';
                statusMsg.textContent = `⏳ Application : ${labelMsg}...`;
            }
            try {
                const res = await fetch(`/api/job/${currentJobId}/rotate-slices`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ action })
                });
                if (!res.ok) throw new Error('Erreur serveur lors de la rotation des coupes');
                const ts = Date.now();
                // Rafraîchir les images dans la modale de prévisualisation PDF
                document.querySelectorAll('.pdf-preview-slice-img').forEach(img => {
                    const fn = img.getAttribute('data-filename');
                    if (fn) img.src = `/api/files/${currentJobId}/${fn}?t=${ts}`;
                });
                // Rafraîchir aussi la galerie principale de l'onglet 2
                if (currentResultData && currentResultData.slice_previews) {
                    renderSliceGallery(currentJobId, currentResultData.slice_previews);
                }
                if (statusMsg) {
                    statusMsg.style.color = '#34d399';
                    statusMsg.textContent = `✅ ${labelMsg} enregistré sur les images du rapport PDF !`;
                }
            } catch (err) {
                if (statusMsg) {
                    statusMsg.style.color = '#ef4444';
                    statusMsg.textContent = `❌ Erreur : ${err.message}`;
                }
            }
        };

        document.getElementById('pdfModalBtnFlipV')?.addEventListener('click', () => {
            applyPdfSliceAction('flip_v', 'Retournement Haut / Bas');
        });
        document.getElementById('pdfModalBtnFlipH')?.addEventListener('click', () => {
            applyPdfSliceAction('flip_h', 'Miroir Droite / Gauche');
        });
        document.getElementById('pdfModalBtnRotateCW')?.addEventListener('click', () => {
            applyPdfSliceAction('rotate_cw', 'Rotation +90°');
        });
        document.getElementById('pdfModalBtnRotate180')?.addEventListener('click', () => {
            applyPdfSliceAction('rotate_180', 'Rotation 180°');
        });
    }

    // =========================================================================
    // ONGLET 6 : SIMULATION 3D D'HÉPATECTOMIE (HD, HD+VHM, HG, HG+VHM, LG)
    // =========================================================================

    function setupHepatectomyToolbar() {
        if (hepToolbarInitialized) return;
        hepToolbarInitialized = true;

        // Boutons de préréglages d'hépatectomie : Foie Complet, HD, HD+VHM, HG, HG+VHM, LG
        document.querySelectorAll('.btn-hep-preset').forEach(btn => {
            btn.addEventListener('click', () => {
                const preset = btn.getAttribute('data-hep-preset') || 'none';
                applyHepatectomyPreset(preset);
            });
        });

        // Vues anatomiques 3D
        document.querySelectorAll('.btn-hep-view').forEach(btn => {
            btn.addEventListener('click', () => {
                const view = btn.getAttribute('data-view');
                hepatectomyViewerInstance?.setAnatomicalView(view);
            });
        });

        // Opacité du parenchyme hépatique restant
        const sliderOp = document.getElementById('hepSliderParenchymaOpacity');
        const lblOp = document.getElementById('hepLblParenchymaOpacity');
        if (sliderOp) {
            sliderOp.addEventListener('input', (e) => {
                const pct = parseFloat(e.target.value);
                const op = isNaN(pct) ? 0.35 : Math.max(0, Math.min(1, pct / 100.0));
                if (lblOp) lblOp.textContent = `${Math.round(op * 100)}%`;
                if (hepatectomyViewerInstance) {
                    if (op <= 0.005) {
                        hepatectomyViewerInstance.setParenchymaOpacity(0.0);
                        hepatectomyViewerInstance.setIsolatedVascularView(true);
                    } else {
                        hepatectomyViewerInstance.setIsolatedVascularView(false);
                        hepatectomyViewerInstance.setParenchymaOpacity(op);
                    }
                }
            });
        }

        // Case à cocher : couper également les pédicules vasculaires du lobe réséqué
        const chkPedicles = document.getElementById('hepCheckboxHideResectedPedicles');
        if (chkPedicles) {
            chkPedicles.addEventListener('change', () => {
                syncHepatectomy3DAndVolumetry();
            });
        }

        // Outils 3D (Recentrer, Rotation horizontale, Capture)
        document.getElementById('hepBtnResetView')?.addEventListener('click', () => {
            hepatectomyViewerInstance?.resetView();
        });
        document.getElementById('hepBtnToggleRotate')?.addEventListener('click', () => {
            hepatectomyViewerInstance?.toggleAutoRotate();
        });
        document.getElementById('hepBtnCapture3D')?.addEventListener('click', () => {
            if (!hepatectomyViewerInstance) return;
            const dataUrl = hepatectomyViewerInstance.captureScreenshot();
            const a = document.createElement('a');
            a.href = dataUrl;
            a.download = `simulation_hepatectomie_${hepActivePreset}_${currentJobId || '3d'}.png`;
            a.click();
        });

        // Bouton Réafficher tous les vaisseaux (sauf VHM si l'hépatectomie en cours retire la VHM)
        document.getElementById('hepBtnShowAllVessels')?.addEventListener('click', () => {
            if (!hepatectomyViewerInstance || !currentResultData?.model_3d?.vessels) return;
            const vessels = currentResultData.model_3d.vessels;
            const hasHvSub = vessels.some(v => v.id === 'hepatic_vein_middle');
            const hasPvSub = vessels.some(v => v.id === 'portal_vein_right') && vessels.some(v => v.id === 'portal_vein_left');
            vessels.forEach(v => {
                if (v.id === 'hepatic_vein' && hasHvSub) {
                    hepatectomyViewerInstance.setMeshVisibility(v.id, false);
                    return;
                }
                if ((v.id === 'portal_vein_right' || v.id === 'portal_vein_left') && !chkPedicles?.checked) {
                    hepatectomyViewerInstance.setMeshVisibility(v.id, false);
                    return;
                }
                if (v.id === 'hepatic_vein_middle') {
                    hepatectomyViewerInstance.setMeshVisibility(v.id, !hepResectVhm);
                    return;
                }
                hepatectomyViewerInstance.setMeshVisibility(v.id, true);
            });
            syncHepatectomy3DAndVolumetry();
        });
    }

    function applyHepatectomyPreset(presetKey) {
        hepActivePreset = presetKey;
        if (presetKey === 'none') {
            hepResectedSegments = new Set();
            hepResectVhm = false;
        } else if (presetKey === 'HD') {
            // HD : Segments 5 + 6 + 7 + 8 retirés, VHM conservée
            hepResectedSegments = new Set([5, 6, 7, 8]);
            hepResectVhm = false;
        } else if (presetKey === 'HD_VHM') {
            // HD + VHM : Segments 5 + 6 + 7 + 8 retirés + VHM retirée
            hepResectedSegments = new Set([5, 6, 7, 8]);
            hepResectVhm = true;
        } else if (presetKey === 'HG') {
            // HG : Segments 2 + 3 + 4 retirés, VHM conservée
            hepResectedSegments = new Set([2, 3, 4]);
            hepResectVhm = false;
        } else if (presetKey === 'HG_VHM') {
            // HG + VHM : Segments 2 + 3 + 4 retirés + VHM retirée
            hepResectedSegments = new Set([2, 3, 4]);
            hepResectVhm = true;
        } else if (presetKey === 'LG') {
            // LG : Segments 2 + 3 retirés, VHM conservée
            hepResectedSegments = new Set([2, 3]);
            hepResectVhm = false;
        }
        syncHepatectomy3DAndVolumetry();
    }

    function detectMatchingHepPreset() {
        const arr = Array.from(hepResectedSegments).sort((a, b) => a - b);
        const key = arr.join(',');
        if (key === '' && !hepResectVhm) return 'none';
        if (key === '5,6,7,8' && !hepResectVhm) return 'HD';
        if (key === '5,6,7,8' && hepResectVhm) return 'HD_VHM';
        if (key === '2,3,4' && !hepResectVhm) return 'HG';
        if (key === '2,3,4' && hepResectVhm) return 'HG_VHM';
        if (key === '2,3' && !hepResectVhm) return 'LG';
        return 'custom';
    }

    async function initHepatectomyTab(jobId, result) {
        if (!jobId || !result) return;
        setupHepatectomyToolbar();

        const canvas = document.getElementById('hepatectomyStlCanvas');
        if (!canvas) return;

        if (!hepatectomyViewerInstance) {
            hepatectomyViewerInstance = new MedicalSTLViewer('hepatectomyStlCanvas');
        }

        const modelInfo = result.model_3d || {};
        const infoText = document.getElementById('hep3dModelInfoText');
        const hasSegments = (modelInfo.has_segments && modelInfo.segments && modelInfo.segments.length > 0);
        const hasVessels = (modelInfo.has_vessels && modelInfo.vessels && modelInfo.vessels.length > 0);

        const meshesToLoad = [];
        const ts = Date.now();

        if (hasSegments) {
            modelInfo.segments.forEach(seg => {
                meshesToLoad.push({
                    id: seg.id,
                    name: seg.name,
                    number: seg.number,
                    subname: seg.subname,
                    lobe: seg.lobe,
                    color_hex: seg.color_hex,
                    color_rgb: seg.color_rgb,
                    volume_cm3: seg.volume_cm3,
                    pct_of_liver: seg.pct_of_liver,
                    is_vessel: false,
                    visible: true,
                    url: `/api/files/${jobId}/${seg.filename}?t=${ts}`
                });
            });
        }

        // Détecter si les 3 veines sus-hépatiques individuelles (RHV, VHM/MHV, LHV) sont présentes
        const vesselsList = hasVessels ? modelInfo.vessels : [];
        const hasHvSubbranches = vesselsList.some(v => v.id === 'hepatic_vein_middle');

        if (hasVessels) {
            vesselsList.forEach(v => {
                // Si les 3 branches VSH (RHV, VHM, LHV) existent, on affiche les 3 branches individuelles
                // et on masque le tronc fusionné `hepatic_vein` pour pouvoir retirer/afficher la VHM indépendamment en 3D !
                let defaultVis = v.visible !== false;
                if (hasHvSubbranches) {
                    if (v.id === 'hepatic_vein') {
                        defaultVis = false;
                    } else if (v.id === 'hepatic_vein_right' || v.id === 'hepatic_vein_middle' || v.id === 'hepatic_vein_left') {
                        defaultVis = true;
                    }
                }
                let displayName = v.name;
                let colorHex = v.color_hex || '#38bdf8';
                let colorRgb = v.color_rgb || [56, 189, 248];
                if (v.id === 'hepatic_vein_middle') {
                    displayName = 'VHM — Veine Hépatique Médiane (MHV)';
                    colorHex = '#38bdf8';
                    colorRgb = [56, 189, 248];
                } else if (v.id === 'hepatic_vein_right') {
                    displayName = 'VSH Droite (RHV)';
                } else if (v.id === 'hepatic_vein_left') {
                    displayName = 'VSH Gauche (LHV)';
                }

                meshesToLoad.push({
                    id: v.id,
                    name: displayName,
                    subname: v.subname || '',
                    color_hex: colorHex,
                    color_rgb: colorRgb,
                    is_vessel: true,
                    is_subbranch: !!v.is_subbranch,
                    visible: defaultVis,
                    url: `/api/files/${jobId}/${v.filename}?t=${ts}`
                });
            });
        }

        if (meshesToLoad.length > 0) {
            if (infoText) infoText.textContent = `Chargement 3D (${modelInfo.segments?.length || 0} segments Couinaud + vaisseaux + VHM + tumeurs)...`;
            try {
                await hepatectomyViewerInstance.loadSegments(meshesToLoad);
                hepLoadedJobId = jobId;

                const sliderOp = document.getElementById('hepSliderParenchymaOpacity');
                const lblOp = document.getElementById('hepLblParenchymaOpacity');
                const initOp = sliderOp ? (parseFloat(sliderOp.value) / 100.0) : 0.35;
                hepatectomyViewerInstance.setParenchymaOpacity(isNaN(initOp) ? 0.35 : initOp);
                if (lblOp) lblOp.textContent = `${Math.round((isNaN(initOp) ? 0.35 : initOp) * 100)}%`;

                if (infoText) {
                    infoText.textContent = `8 segments de Couinaud • VHM & Vaisseaux • Tumeurs • ${hepatectomyViewerInstance.trianglesCount.toLocaleString('fr-FR')} polygones`;
                }
            } catch (err) {
                console.warn("Erreur chargement 3D Onglet Hépatectomie :", err);
            }
        }

        buildHepatectomyPillsUI(result);
        syncHepatectomy3DAndVolumetry();
    }

    function buildHepatectomyPillsUI(result) {
        const segPillsContainer = document.getElementById('hepSegmentsPillsContainer');
        const vesPillsContainer = document.getElementById('hepVesselsPillsContainer');
        const modelInfo = (result && result.model_3d) || {};
        const couinaud = result?.couinaud_segments || result?.liver?.couinaud_segments || {};

        if (segPillsContainer) {
            segPillsContainer.innerHTML = '';
            for (let sNum = 1; sNum <= 8; sNum++) {
                const segKey = `liver_segment_${sNum}`;
                const segMeta = couinaud[segKey] || (modelInfo.segments || []).find(s => s.id === segKey) || {};
                const roman = segMeta.couinaud_number || segMeta.number || String(sNum);
                const vol = segMeta.volume_cm3 !== undefined ? segMeta.volume_cm3 : '--';
                const colorHex = segMeta.color_hex || '#38bdf8';

                const pill = document.createElement('button');
                pill.type = 'button';
                pill.className = 'segment-pill active';
                pill.setAttribute('data-hep-seg-num', String(sNum));
                pill.style.setProperty('--pill-color', colorHex);
                pill.title = `Segment ${roman} (${vol} cm³) — Cliquer pour retirer ou conserver dans l'hépatectomie`;
                pill.innerHTML = `
                    <span class="segment-pill-eye">🟢</span>
                    <span class="segment-pill-dot" style="background:${colorHex};box-shadow:0 0 6px ${colorHex};"></span>
                    <span class="segment-pill-name" style="font-weight:700;">Seg ${roman}</span>
                    <span class="segment-pill-vol">${vol} cm³</span>
                `;
                pill.addEventListener('click', () => {
                    if (hepResectedSegments.has(sNum)) {
                        hepResectedSegments.delete(sNum);
                    } else {
                        hepResectedSegments.add(sNum);
                    }
                    hepActivePreset = detectMatchingHepPreset();
                    syncHepatectomy3DAndVolumetry();
                });
                segPillsContainer.appendChild(pill);
            }

            // Pastille dédiée VHM (Veine Hépatique Médiane) dans la barre des segments/résection
            const vhmPill = document.createElement('button');
            vhmPill.type = 'button';
            vhmPill.id = 'hepPillVhmToggle';
            vhmPill.className = 'segment-pill active';
            vhmPill.style.setProperty('--pill-color', '#38bdf8');
            vhmPill.style.border = '1.5px solid #38bdf8';
            vhmPill.title = 'Veine Hépatique Médiane (VHM / MHV — Ligne de Cantlie) — Cliquer pour sacrifier (+VHM) ou préserver la VHM';
            vhmPill.innerHTML = `
                <span class="segment-pill-eye">🟢</span>
                <span class="segment-pill-dot" style="background:#38bdf8;box-shadow:0 0 8px #38bdf8;"></span>
                <span class="segment-pill-name" style="font-weight:800; color:#38bdf8;">VHM (Veine Hépatique Médiane)</span>
            `;
            vhmPill.addEventListener('click', () => {
                hepResectVhm = !hepResectVhm;
                hepActivePreset = detectMatchingHepPreset();
                syncHepatectomy3DAndVolumetry();
            });
            segPillsContainer.appendChild(vhmPill);
        }

        if (vesPillsContainer && modelInfo.vessels) {
            vesPillsContainer.innerHTML = '';
            const hasHvSub = modelInfo.vessels.some(v => v.id === 'hepatic_vein_middle');

            modelInfo.vessels.forEach(v => {
                // Masquer de la barre de pastilles le tronc VSH global fusionné quand les 3 VSH (Droite, VHM, Gauche) sont disponibles
                if (hasHvSub && v.id === 'hepatic_vein') return;

                let label = v.name.replace(/^↳\s*/, '');
                if (v.id === 'hepatic_vein_middle') label = 'VHM (VSH Médiane)';
                const colorHex = v.id === 'hepatic_vein_middle' ? '#38bdf8' : (v.color_hex || '#38bdf8');

                const vPill = document.createElement('button');
                vPill.type = 'button';
                vPill.className = 'segment-pill active';
                vPill.setAttribute('data-hep-vessel-id', v.id);
                vPill.style.setProperty('--pill-color', colorHex);
                vPill.title = `${label} — Cliquer pour afficher / masquer en 3D`;
                vPill.innerHTML = `
                    <span class="segment-pill-eye">👁️</span>
                    <span class="segment-pill-dot" style="background:${colorHex};box-shadow:0 0 6px ${colorHex};"></span>
                    <span class="segment-pill-name" style="font-weight:700;">${escapeHtml(label)}</span>
                `;
                vPill.addEventListener('click', () => {
                    if (v.id === 'hepatic_vein_middle') {
                        hepResectVhm = !hepResectVhm;
                        hepActivePreset = detectMatchingHepPreset();
                        syncHepatectomy3DAndVolumetry();
                    } else if (hepatectomyViewerInstance) {
                        const isVis = hepatectomyViewerInstance.toggleMeshVisibility(v.id);
                        vPill.classList.toggle('active', isVis);
                        vPill.classList.toggle('hidden-seg', !isVis);
                        const eye = vPill.querySelector('.segment-pill-eye');
                        if (eye) eye.textContent = isVis ? '👁️' : '🚫';
                    }
                });
                vesPillsContainer.appendChild(vPill);
            });
        }
    }

    function syncHepatectomy3DAndVolumetry() {
        const result = currentResultData;
        if (!result) return;

        const ROMAN = { 1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V', 6: 'VI', 7: 'VII', 8: 'VIII' };
        const PROCEDURE_LABELS = {
            'none': '🫀 Foie Complet Pré-Opératoire (Segments I à VIII + VHM)',
            'HD': '🔪 HD — Hépatectomie Droite (Retrait Seg. 5+6+7+8 • VHM préservée)',
            'HD_VHM': '🔪 HD + VHM — Hépatectomie Droite élargie à la VHM (Retrait Seg. 5+6+7+8 + VHM)',
            'HG': '🔪 HG — Hépatectomie Gauche (Retrait Seg. 2+3+4 • VHM préservée)',
            'HG_VHM': '🔪 HG + VHM — Hépatectomie Gauche élargie à la VHM (Retrait Seg. 2+3+4 + VHM)',
            'LG': '🔪 LG — Lobectomie Gauche (Retrait Seg. 2+3 • VHM préservée)',
            'custom': '🔪 Hépatectomie Personnalisée'
        };

        // 1. Mettre à jour l'état visuel des 6 boutons de préréglages
        document.querySelectorAll('.btn-hep-preset').forEach(btn => {
            const p = btn.getAttribute('data-hep-preset');
            const isActive = (p === hepActivePreset);
            btn.classList.toggle('active', isActive);
            if (isActive) {
                btn.style.borderWidth = '2px';
                btn.style.borderColor = '#38bdf8';
                btn.style.background = 'rgba(56, 189, 248, 0.18)';
                btn.style.boxShadow = '0 0 15px rgba(56, 189, 248, 0.25)';
            } else {
                btn.style.borderWidth = '1px';
                btn.style.borderColor = 'rgba(255, 255, 255, 0.16)';
                btn.style.background = 'rgba(15, 23, 42, 0.75)';
                btn.style.boxShadow = 'none';
            }
        });

        const procBadge = document.getElementById('hepActiveProcedureBadge');
        const overlayStatus = document.getElementById('hep3dOverlayStatus');
        const labelStr = PROCEDURE_LABELS[hepActivePreset] || PROCEDURE_LABELS['custom'];
        if (procBadge) procBadge.textContent = labelStr;
        if (overlayStatus) overlayStatus.textContent = labelStr;

        // 2. Mettre à jour la visibilité 3D des 8 segments et de la VHM (+ pédicules si cochés)
        const modelInfo = result.model_3d || {};
        const vesselsList = modelInfo.vessels || [];
        const hasHvSub = vesselsList.some(v => v.id === 'hepatic_vein_middle');
        const hasPvSub = vesselsList.some(v => v.id === 'portal_vein_right') && vesselsList.some(v => v.id === 'portal_vein_left');
        const hideResectedPedicles = document.getElementById('hepCheckboxHideResectedPedicles')?.checked || false;

        const rightAllResected = [5, 6, 7, 8].every(n => hepResectedSegments.has(n));
        const leftAllResected = [2, 3, 4].every(n => hepResectedSegments.has(n));
        const leftLatResected = [2, 3].every(n => hepResectedSegments.has(n));

        if (hepatectomyViewerInstance && hepatectomyViewerInstance.meshes) {
            for (let sNum = 1; sNum <= 8; sNum++) {
                const segId = `liver_segment_${sNum}`;
                const keepSeg = !hepResectedSegments.has(sNum);
                hepatectomyViewerInstance.setMeshVisibility(segId, keepSeg);
            }

            // Visibilité de la VHM (Veine Hépatique Médiane = hepatic_vein_middle)
            if (hasHvSub) {
                hepatectomyViewerInstance.setMeshVisibility('hepatic_vein', false);
                hepatectomyViewerInstance.setMeshVisibility('hepatic_vein_middle', !hepResectVhm);

                // VSH Droite & VSH Gauche : visibles par défaut, ou coupées avec le lobe si l'option est cochée
                const showRhv = hideResectedPedicles ? !rightAllResected : true;
                const showLhv = hideResectedPedicles ? !leftLatResected : true;
                hepatectomyViewerInstance.setMeshVisibility('hepatic_vein_right', showRhv);
                hepatectomyViewerInstance.setMeshVisibility('hepatic_vein_left', showLhv);
            }

            // Veine Porte unifiée
            hepatectomyViewerInstance.setMeshVisibility('portal_vein', true);
        }

        // 3. Synchroniser les pastilles de segments & VHM sous le viewer 3D
        let keptCount = 0;
        for (let sNum = 1; sNum <= 8; sNum++) {
            const isKept = !hepResectedSegments.has(sNum);
            if (isKept) keptCount++;
            const pill = document.querySelector(`[data-hep-seg-num="${sNum}"]`);
            if (pill) {
                pill.classList.toggle('active', isKept);
                pill.classList.toggle('hidden-seg', !isKept);
                const eye = pill.querySelector('.segment-pill-eye');
                if (eye) eye.textContent = isKept ? '🟢' : '🔴';
            }
        }
        const vhmTogglePill = document.getElementById('hepPillVhmToggle');
        if (vhmTogglePill) {
            const vhmKept = !hepResectVhm;
            vhmTogglePill.classList.toggle('active', vhmKept);
            vhmTogglePill.classList.toggle('hidden-seg', !vhmKept);
            const eye = vhmTogglePill.querySelector('.segment-pill-eye');
            if (eye) eye.textContent = vhmKept ? '🟢' : '🔴';
        }

        // Synchroniser les pastilles de vaisseaux
        document.querySelectorAll('[data-hep-vessel-id]').forEach(vPill => {
            const vId = vPill.getAttribute('data-hep-vessel-id');
            const meshObj = hepatectomyViewerInstance?.meshes?.find(m => m.id === vId);
            const isVis = meshObj ? meshObj.visible : (vId === 'hepatic_vein_middle' ? !hepResectVhm : true);
            vPill.classList.toggle('active', isVis);
            vPill.classList.toggle('hidden-seg', !isVis);
            const eye = vPill.querySelector('.segment-pill-eye');
            if (eye) eye.textContent = isVis ? '👁️' : '🚫';
        });

        const counterEl = document.getElementById('hepVisibleSegmentsCounter');
        if (counterEl) {
            counterEl.textContent = `${keptCount} / 8 segments conservés • VHM ${hepResectVhm ? 'réséquée 🔴' : 'préservée 🟢'}`;
        }

        // 4. Calculs Volumétriques Dynamiques (Total, FLR, Réséqué, Impact VHM, Secteurs & Couinaud I-VIII)
        const liver = result.liver || {};
        const couinaud = result.couinaud_segments || liver.couinaud_segments || {};
        const drainageBreakdown = result.advanced_liver_analysis?.alive_vascular_territories?.segment_drainage_breakdown || {};
        const mhvTerritoryInfo = result.advanced_liver_analysis?.alive_vascular_territories?.hepatic_vein_drainage?.mhv || {};

        const segVolumes = {};
        let sumAllSegments = 0;
        for (let sNum = 1; sNum <= 8; sNum++) {
            const segKey = `liver_segment_${sNum}`;
            const segObj = couinaud[segKey] || (modelInfo.segments || []).find(s => s.id === segKey) || {};
            const v = parseFloat(segObj.volume_cm3) || 0;
            segVolumes[sNum] = v;
            sumAllSegments += v;
        }
        const totalLiverVol = sumAllSegments > 0 ? sumAllSegments : (parseFloat(liver.volume_cm3) || 0);

        let flrVol = 0;
        let resectedVol = 0;
        let congestedVhmVol = 0;

        for (let sNum = 1; sNum <= 8; sNum++) {
            const v = segVolumes[sNum];
            if (hepResectedSegments.has(sNum)) {
                resectedVol += v;
            } else {
                flrVol += v;
                // Si la VHM est réséquée (+VHM), calculer la congestion veineuse sur les segments paramédians restants (Seg IV ou Seg V/VIII)
                if (hepResectVhm && (sNum === 4 || sNum === 5 || sNum === 8)) {
                    const drainInfo = drainageBreakdown[`segment_${sNum}`];
                    let mhvRatio = 0;
                    if (drainInfo && drainInfo.mhv_pct !== undefined) {
                        mhvRatio = parseFloat(drainInfo.mhv_pct) / 100.0;
                    } else {
                        // Ratios anatomiques de drainage VHM (Cantlie) par défaut si non pré-calculés
                        if (sNum === 4) mhvRatio = 0.65;
                        else if (sNum === 5) mhvRatio = 0.25;
                        else if (sNum === 8) mhvRatio = 0.50;
                    }
                    congestedVhmVol += v * mhvRatio;
                }
            }
        }

        const flrPctTotal = totalLiverVol > 0 ? (flrVol / totalLiverVol) * 100 : 0;
        const resectedPctTotal = totalLiverVol > 0 ? (resectedVol / totalLiverVol) * 100 : 0;
        const funcFlrVol = Math.max(0, flrVol - congestedVhmVol);
        const funcFlrPct = totalLiverVol > 0 ? (funcFlrVol / totalLiverVol) * 100 : 0;
        const congestedPct = totalLiverVol > 0 ? (congestedVhmVol / totalLiverVol) * 100 : 0;

        // Ratio FLR / Poids du patient (Critères de Lille : seuil >= 0.5%)
        const weightInputVal = parseFloat(document.getElementById('quickWeight')?.value);
        const lilleObj = result.lille_criteria || liver.lille_criteria || {};
        const patientWeightKg = (!isNaN(weightInputVal) && weightInputVal > 0)
            ? weightInputVal
            : (parseFloat(lilleObj.patient_weight_kg) || parseFloat(result.patient_info?.patient_weight) || 75);
        const flrBwPct = patientWeightKg > 0 ? (flrVol / (patientWeightKg * 10.0)) : null; // cm3 / (kg * 1000) * 100 = cm3 / (kg * 10)

        // Mise à jour des 4 KPI Cards en haut de l'onglet 6
        const elFlrVol = document.getElementById('hepFlrVolCm3');
        const elFlrPct = document.getElementById('hepFlrPctTotal');
        const elFlrBw = document.getElementById('hepFlrBwPct');
        if (elFlrVol) elFlrVol.textContent = flrVol.toFixed(1).replace('.', ',');
        if (elFlrPct) elFlrPct.textContent = `${flrPctTotal.toFixed(1)}% du foie total`;
        if (elFlrBw) elFlrBw.textContent = flrBwPct !== null ? `• ${flrBwPct.toFixed(2)}% du poids (${patientWeightKg} kg)` : '';

        const elFuncVol = document.getElementById('hepFuncFlrVolCm3');
        const elFuncPct = document.getElementById('hepFuncFlrPct');
        const elCongSub = document.getElementById('hepCongestedVolSub');
        if (elFuncVol) elFuncVol.textContent = funcFlrVol.toFixed(1).replace('.', ',');
        if (elFuncPct) elFuncPct.textContent = `${funcFlrPct.toFixed(1)}% fonctionnel`;
        if (elCongSub) {
            if (hepResectVhm && congestedVhmVol > 0.5) {
                elCongSub.style.color = '#f59e0b';
                elCongSub.textContent = `• Congestion VHM : −${congestedVhmVol.toFixed(1)} cm³ (${congestedPct.toFixed(1)}%)`;
            } else {
                elCongSub.style.color = 'var(--text-dim)';
                elCongSub.textContent = '• Congestion VHM : 0 cm³ (VHM intacte)';
            }
        }

        const elResVol = document.getElementById('hepResectedVolCm3');
        const elResPct = document.getElementById('hepResectedPctTotal');
        const elResList = document.getElementById('hepResectedSegmentsList');
        if (elResVol) elResVol.textContent = resectedVol.toFixed(1).replace('.', ',');
        if (elResPct) elResPct.textContent = `${resectedPctTotal.toFixed(1)}% réséqué`;
        if (elResList) {
            const resRomans = Array.from(hepResectedSegments).sort((a, b) => a - b).map(n => ROMAN[n]);
            if (resRomans.length === 0 && !hepResectVhm) {
                elResList.textContent = '• Aucun segment retiré';
            } else {
                const segTxt = resRomans.length > 0 ? `Seg. ${resRomans.join('+')}` : 'Aucun segment';
                const vhmTxt = hepResectVhm ? ' + VHM' : '';
                elResList.textContent = `• Retrait : ${segTxt}${vhmTxt}`;
            }
        }

        const elVhmStatus = document.getElementById('hepVhmStatusText');
        const elSafetyBadge = document.getElementById('hepSafetyBadge');
        const elTumClearance = document.getElementById('hepTumourClearanceBadge');
        if (elVhmStatus) {
            if (hepResectVhm) {
                elVhmStatus.style.color = '#f87171';
                elVhmStatus.textContent = '🔴 VHM Réséquée (+VHM)';
            } else {
                elVhmStatus.style.color = '#34d399';
                elVhmStatus.textContent = '🟢 VHM Préservée';
            }
        }
        if (elSafetyBadge) {
            if (funcFlrPct >= 30.0) {
                elSafetyBadge.className = 'badge badge-success';
                elSafetyBadge.textContent = `FLR ${funcFlrPct.toFixed(1)}% ≥ 30% • Sécurisé`;
            } else if (funcFlrPct >= 20.0) {
                elSafetyBadge.className = 'badge badge-warning';
                elSafetyBadge.textContent = `FLR ${funcFlrPct.toFixed(1)}% (20–30%) • Limite / PVE à discuter`;
            } else {
                elSafetyBadge.className = 'badge badge-danger';
                elSafetyBadge.textContent = `FLR ${funcFlrPct.toFixed(1)}% < 20% • Risque IHC / PVE requis`;
            }
        }

        // Vérifier si la tumeur principale est incluse dans les segments réséqués
        const lesions = result.advanced_liver_analysis?.lesion_and_margin_mapping?.lesions || [];
        if (elTumClearance) {
            if (lesions.length > 0 && hepResectedSegments.size > 0) {
                const l0 = lesions[0];
                const overlap = l0.couinaud_overlap_pct || {};
                let resectedTumourPct = 0;
                Object.entries(overlap).forEach(([segLabel, pctVal]) => {
                    const m = segLabel.match(/(\d+)/);
                    if (m && hepResectedSegments.has(parseInt(m[1], 10))) {
                        resectedTumourPct += parseFloat(pctVal) || 0;
                    }
                });
                if (resectedTumourPct >= 90) {
                    elTumClearance.style.color = '#34d399';
                    elTumClearance.textContent = `• 🎯 Tumeur retirée (${resectedTumourPct.toFixed(0)}%)`;
                } else if (resectedTumourPct > 5) {
                    elTumClearance.style.color = '#f59e0b';
                    elTumClearance.textContent = `• ⚠️ Tumeur partiellement réséquée (${resectedTumourPct.toFixed(0)}%)`;
                } else {
                    elTumClearance.style.color = '#f87171';
                    elTumClearance.textContent = `• ⚠️ Tumeur dans le foie restant (${l0.primary_segment || ''})`;
                }
            } else {
                elTumClearance.textContent = '';
            }
        }

        // 5. Mise à jour des 4 Cartes de Volumétrie Sectorielle
        const updateSectorCard = (segNums, remVolId, initVolId, pctTotalId, pctFlrId, badgeId) => {
            let initSum = 0;
            let remSum = 0;
            segNums.forEach(n => {
                initSum += segVolumes[n] || 0;
                if (!hepResectedSegments.has(n)) {
                    remSum += segVolumes[n] || 0;
                }
            });
            const pctTot = totalLiverVol > 0 ? (remSum / totalLiverVol) * 100 : 0;
            const pctFlr = flrVol > 0 ? (remSum / flrVol) * 100 : 0;

            const remEl = document.getElementById(remVolId);
            const initEl = document.getElementById(initVolId);
            const pctTotEl = document.getElementById(pctTotalId);
            const pctFlrEl = document.getElementById(pctFlrId);
            const badgeEl = document.getElementById(badgeId);

            if (remEl) remEl.textContent = remSum.toFixed(1).replace('.', ',');
            if (initEl) initEl.textContent = initSum.toFixed(1).replace('.', ',');
            if (pctTotEl) pctTotEl.textContent = `${pctTot.toFixed(1)}% du foie total`;
            if (pctFlrEl) pctFlrEl.textContent = `${pctFlr.toFixed(1)}% du FLR`;
            if (badgeEl) {
                if (remSum <= 0.05) {
                    badgeEl.className = 'badge badge-danger';
                    badgeEl.textContent = '🔴 Réséqué (0%)';
                } else if (Math.abs(remSum - initSum) <= 0.1) {
                    badgeEl.className = 'badge badge-success';
                    badgeEl.textContent = '🟢 Conservé (100%)';
                } else {
                    const keptRatio = initSum > 0 ? Math.round((remSum / initSum) * 100) : 0;
                    badgeEl.className = 'badge badge-warning';
                    badgeEl.textContent = `🟡 Partiel (${keptRatio}%)`;
                }
            }
        };

        // Foie Droit (V, VI, VII, VIII)
        updateSectorCard([5, 6, 7, 8], 'hepSectorRightRemVol', 'hepSectorRightInitVol', 'hepSectorRightPctTotal', 'hepSectorRightPctFlr', 'hepSectorRightBadge');
        // Foie Gauche (II, III, IV)
        updateSectorCard([2, 3, 4], 'hepSectorLeftRemVol', 'hepSectorLeftInitVol', 'hepSectorLeftPctTotal', 'hepSectorLeftPctFlr', 'hepSectorLeftBadge');
        // Lobe Gauche / Secteur latéral gauche (II, III)
        updateSectorCard([2, 3], 'hepSectorLeftLatRemVol', 'hepSectorLeftLatInitVol', 'hepSectorLeftLatPctTotal', 'hepSectorLeftLatPctFlr', 'hepSectorLeftLatBadge');

        // Carte Lobe Caudé (Seg I) & Segment IV
        const seg1Rem = hepResectedSegments.has(1) ? 0 : segVolumes[1];
        const seg4Rem = hepResectedSegments.has(4) ? 0 : segVolumes[4];
        const seg1Pct = totalLiverVol > 0 ? (seg1Rem / totalLiverVol) * 100 : 0;
        const seg4Pct = totalLiverVol > 0 ? (seg4Rem / totalLiverVol) * 100 : 0;
        const elCaudRem = document.getElementById('hepSectorCaudateRemVol');
        const elSeg4Rem = document.getElementById('hepSectorSeg4RemVol');
        const elCaudPct = document.getElementById('hepSectorCaudatePctTotal');
        const elSeg4Pct = document.getElementById('hepSectorSeg4PctTotal');
        const elCaudBadge = document.getElementById('hepSectorCaudateBadge');
        if (elCaudRem) elCaudRem.textContent = seg1Rem.toFixed(1).replace('.', ',');
        if (elSeg4Rem) elSeg4Rem.textContent = seg4Rem.toFixed(1).replace('.', ',');
        if (elCaudPct) elCaudPct.textContent = `Seg I : ${seg1Pct.toFixed(1)}% (${segVolumes[1].toFixed(0)} cm³)`;
        if (elSeg4Pct) elSeg4Pct.textContent = `Seg IV : ${seg4Pct.toFixed(1)}% (${segVolumes[4].toFixed(0)} cm³)`;
        if (elCaudBadge) {
            const s1Kept = !hepResectedSegments.has(1);
            const s4Kept = !hepResectedSegments.has(4);
            if (s1Kept && s4Kept) {
                elCaudBadge.className = 'badge badge-success';
                elCaudBadge.textContent = '🟢 I & IV Conservés';
            } else if (!s1Kept && !s4Kept) {
                elCaudBadge.className = 'badge badge-danger';
                elCaudBadge.textContent = '🔴 I & IV Réséqués';
            } else {
                elCaudBadge.className = 'badge badge-warning';
                elCaudBadge.textContent = s1Kept ? '🟢 Seg I gardé / 🔴 IV réséqué' : '🔴 Seg I réséqué / 🟢 IV gardé';
            }
        }

        // Barre de progression visuelle FLR Fonctionnel / Congestion VHM / Pièce Réséquée
        const barFlrLbl = document.getElementById('hepBarFlrLabel');
        const barCongLbl = document.getElementById('hepBarCongestedLabel');
        const barResLbl = document.getElementById('hepBarResectedLabel');
        const barFuncFill = document.getElementById('hepBarFuncFlrFill');
        const barCongFill = document.getElementById('hepBarCongestedFill');
        if (barFlrLbl) barFlrLbl.textContent = `${flrPctTotal.toFixed(1)}% (${flrVol.toFixed(0)} cm³)`;
        if (barCongLbl) {
            barCongLbl.textContent = (hepResectVhm && congestedVhmVol > 0.5)
                ? `⚠️ Zone VHM congestionnée : ${congestedPct.toFixed(1)}% (${congestedVhmVol.toFixed(0)} cm³)`
                : '';
        }
        if (barResLbl) barResLbl.textContent = `${resectedPctTotal.toFixed(1)}% (${resectedVol.toFixed(0)} cm³)`;
        if (barFuncFill) barFuncFill.style.width = `${Math.max(0, Math.min(100, funcFlrPct))}%`;
        if (barCongFill) barCongFill.style.width = `${Math.max(0, Math.min(100, congestedPct))}%`;

        // 6. Tableau Détaillé des 8 Segments de Couinaud (I à VIII) + Ligne VHM
        const tbody = document.getElementById('hepCouinaudTableBody');
        const tfoot = document.getElementById('hepCouinaudTableFoot');
        if (tbody) {
            tbody.innerHTML = '';

            for (let sNum = 1; sNum <= 8; sNum++) {
                const segKey = `liver_segment_${sNum}`;
                const seg = couinaud[segKey] || (modelInfo.segments || []).find(s => s.id === segKey) || {};
                const roman = seg.couinaud_number || seg.number || ROMAN[sNum];
                const desc = seg.anatomical_description || seg.subname || '';
                const lobe = seg.lobe || (sNum >= 5 ? 'Foie droit' : (sNum === 1 ? 'Lobe caudé' : 'Foie gauche'));
                const colorHex = seg.color_hex || '#38bdf8';
                const initV = segVolumes[sNum] || 0;
                const isResected = hepResectedSegments.has(sNum);
                const remV = isResected ? 0 : initV;
                const pctTotal = totalLiverVol > 0 ? (initV / totalLiverVol) * 100 : 0;
                const pctOfFlr = (!isResected && flrVol > 0) ? (remV / flrVol) * 100 : 0;

                // Vérifier si ce segment restant subit une congestion liée à la résection de la VHM
                let vhmCongNote = '';
                if (!isResected && hepResectVhm && (sNum === 4 || sNum === 5 || sNum === 8)) {
                    const drainInfo = drainageBreakdown[`segment_${sNum}`];
                    const mhvPct = (drainInfo && drainInfo.mhv_pct !== undefined)
                        ? parseFloat(drainInfo.mhv_pct)
                        : (sNum === 4 ? 65 : (sNum === 5 ? 25 : 50));
                    if (mhvPct > 5) {
                        const congMl = (initV * mhvPct) / 100.0;
                        vhmCongNote = `<div style="font-size:0.7rem;color:#f59e0b;margin-top:0.15rem;">⚠️ Drainage VHM coupé : ${congMl.toFixed(1)} cm³ (${mhvPct.toFixed(0)}%)</div>`;
                    }
                }

                const tr = document.createElement('tr');
                tr.style.background = isResected ? 'rgba(239, 68, 68, 0.07)' : 'transparent';
                tr.style.opacity = isResected ? '0.72' : '1';
                tr.innerHTML = `
                    <td>
                        <div style="display:flex;align-items:center;gap:0.45rem;">
                            <span class="segment-color-dot" style="background-color:${colorHex};box-shadow:0 0 6px ${colorHex}88;"></span>
                            <div>
                                <div style="color:${colorHex};font-weight:700;${isResected ? 'text-decoration:line-through;' : ''}">Segment ${roman}</div>
                                <div style="font-size:0.72rem;color:var(--text-dim);">${escapeHtml(desc)}</div>
                            </div>
                        </div>
                    </td>
                    <td><span style="background:rgba(255,255,255,0.06);padding:0.18rem 0.45rem;border-radius:4px;font-size:0.73rem;">${escapeHtml(lobe)}</span></td>
                    <td style="text-align:center;">
                        <span class="badge ${isResected ? 'badge-danger' : 'badge-success'}" style="font-size:0.72rem;">
                            ${isResected ? '🔴 Réséqué' : '🟢 Restant (FLR)'}
                        </span>
                        ${vhmCongNote}
                    </td>
                    <td style="text-align:right;color:var(--text-muted);">${initV.toFixed(1)} cm³</td>
                    <td style="text-align:right;font-weight:700;color:${isResected ? '#f87171' : '#34d399'};">
                        ${isResected ? '0.0 cm³' : `${remV.toFixed(1)} cm³`}
                    </td>
                    <td style="text-align:right;color:var(--accent-liver);font-weight:600;">
                        ${isResected ? `<span style="text-decoration:line-through;color:var(--text-dim);">${pctTotal.toFixed(1)}%</span>` : `${pctTotal.toFixed(1)}%`}
                    </td>
                    <td style="text-align:right;font-weight:700;color:${isResected ? 'var(--text-dim)' : '#38bdf8'};">
                        ${isResected ? '0%' : `${pctOfFlr.toFixed(1)}%`}
                    </td>
                    <td style="text-align:center;">
                        <button type="button" class="btn btn-sm btn-hep-table-seg-toggle" data-seg-num="${sNum}" style="padding:0.22rem 0.55rem;font-size:0.73rem;border:1px solid ${isResected ? 'rgba(16,185,129,0.5)' : 'rgba(239,68,68,0.45)'};background:${isResected ? 'rgba(16,185,129,0.14)' : 'rgba(239,68,68,0.14)'};color:${isResected ? '#34d399' : '#fca5a5'};border-radius:6px;cursor:pointer;">
                            ${isResected ? '↩️ Garder' : '✂️ Retirer'}
                        </button>
                    </td>
                `;
                tbody.appendChild(tr);
            }

            // Ligne dédiée pour la VHM (Veine Hépatique Médiane)
            const vhmDrainVol = mhvTerritoryInfo.volume_ml !== undefined ? `${mhvTerritoryInfo.volume_ml} cm³ drainés` : 'Scissure de Cantlie (IV / V-VIII)';
            const vhmTr = document.createElement('tr');
            vhmTr.style.background = hepResectVhm ? 'rgba(239, 68, 68, 0.12)' : 'rgba(56, 189, 248, 0.08)';
            vhmTr.style.borderTop = '1px solid rgba(56, 189, 248, 0.28)';
            vhmTr.innerHTML = `
                <td>
                    <div style="display:flex;align-items:center;gap:0.45rem;">
                        <span class="segment-color-dot" style="background-color:#38bdf8;box-shadow:0 0 8px #38bdf8;"></span>
                        <div>
                            <div style="color:#38bdf8;font-weight:800;${hepResectVhm ? 'text-decoration:line-through;' : ''}">VHM — Veine Hépatique Médiane</div>
                            <div style="font-size:0.72rem;color:var(--text-dim);">Ligne de Cantlie (Drainage Seg. IV &amp; V/VIII)</div>
                        </div>
                    </div>
                </td>
                <td><span style="background:rgba(56,189,248,0.15);color:#bae6fd;padding:0.18rem 0.45rem;border-radius:4px;font-size:0.73rem;">Axe Veineux Médian</span></td>
                <td style="text-align:center;">
                    <span class="badge ${hepResectVhm ? 'badge-danger' : 'badge-success'}" style="font-size:0.72rem;">
                        ${hepResectVhm ? '🔴 VHM Réséquée (+VHM)' : '🟢 VHM Préservée'}
                    </span>
                </td>
                <td colspan="4" style="text-align:right;font-size:0.76rem;color:${hepResectVhm ? '#f59e0b' : '#94a3b8'};">
                    ${hepResectVhm
                        ? `⚠️ Territoire VHM dans le FLR privé de drainage médian : <strong>${congestedVhmVol.toFixed(1)} cm³</strong> (${congestedPct.toFixed(1)}% du foie)`
                        : `✓ Drainage veineux médian préservé (${escapeHtml(String(vhmDrainVol))})`}
                </td>
                <td style="text-align:center;">
                    <button type="button" id="btnHepTableToggleVhm" class="btn btn-sm" style="padding:0.22rem 0.55rem;font-size:0.73rem;border:1px solid ${hepResectVhm ? 'rgba(16,185,129,0.5)' : 'rgba(239,68,68,0.45)'};background:${hepResectVhm ? 'rgba(16,185,129,0.14)' : 'rgba(239,68,68,0.14)'};color:${hepResectVhm ? '#34d399' : '#fca5a5'};border-radius:6px;cursor:pointer;">
                        ${hepResectVhm ? '↩️ Garder VHM' : '✂️ Retirer VHM'}
                    </button>
                </td>
            `;
            tbody.appendChild(vhmTr);

            // Événements de clic dans le tableau Couinaud
            tbody.querySelectorAll('.btn-hep-table-seg-toggle').forEach(btn => {
                btn.addEventListener('click', () => {
                    const sNum = parseInt(btn.getAttribute('data-seg-num'), 10);
                    if (!sNum) return;
                    if (hepResectedSegments.has(sNum)) {
                        hepResectedSegments.delete(sNum);
                    } else {
                        hepResectedSegments.add(sNum);
                    }
                    hepActivePreset = detectMatchingHepPreset();
                    syncHepatectomy3DAndVolumetry();
                });
            });

            document.getElementById('btnHepTableToggleVhm')?.addEventListener('click', () => {
                hepResectVhm = !hepResectVhm;
                hepActivePreset = detectMatchingHepPreset();
                syncHepatectomy3DAndVolumetry();
            });
        }

        if (tfoot) {
            tfoot.innerHTML = `
                <tr>
                    <td colspan="2" style="color:#fff;">TOTAL FOIE / BILAN D'HÉPATECTOMIE</td>
                    <td style="text-align:center;">
                        <span style="color:#34d399;">${8 - hepResectedSegments.size} gardés</span> /
                        <span style="color:#f87171;">${hepResectedSegments.size} retirés</span>
                    </td>
                    <td style="text-align:right;color:#e2e8f0;">${totalLiverVol.toFixed(1)} cm³</td>
                    <td style="text-align:right;color:#34d399;font-size:0.92rem;">
                        ${flrVol.toFixed(1)} cm³
                        ${(hepResectVhm && congestedVhmVol > 0.5) ? `<div style="font-size:0.72rem;color:#38bdf8;">(${funcFlrVol.toFixed(1)} cm³ non-cong.)</div>` : ''}
                    </td>
                    <td style="text-align:right;color:#34d399;">${flrPctTotal.toFixed(1)}% restants</td>
                    <td style="text-align:right;color:#38bdf8;">100% du FLR</td>
                    <td style="text-align:center;">
                        <button type="button" id="btnHepTableResetAll" class="btn btn-secondary btn-sm" style="padding:0.2rem 0.5rem;font-size:0.72rem;">↺ Tout garder</button>
                    </td>
                </tr>
            `;
            document.getElementById('btnHepTableResetAll')?.addEventListener('click', () => {
                applyHepatectomyPreset('none');
            });
        }
    }

    // Initialisation de la barre d'outils d'Hépatectomie (Onglet 6)
    setupHepatectomyToolbar();

    // Initialisation de la barre d'outils et du modal de rotation des coupes
    setupSliceToolbar();

    // Initialisation de la modale de prévisualisation et validation avant impression PDF
    setupPdfPreviewModal();

    // Initialisation du modal des mises à jour Slicer
    setupSlicerUpdatesModal();

    // Chargement initial de l'historique
    loadHistory();
});
