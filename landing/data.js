/* GliderBench brochure — real data, extracted from this repo.
   Sources: agent_runs run_summary.json + scorecard.md, README.md,
   workspace telemetry.csv. Nothing here is invented. */
window.GB = (function () {
  // Side-view test-flight trails (x_m downrange, z_m altitude) for
  // qwen4_35b_a3b_iter, in flight order. Downsampled to ~0.2 s samples.
  var flights = [
    { id: "st_t1",     n: 1,  max_x: 21.42, t: 3.73,
      pts: [[0,1.8],[2.414,2.039],[4.583,2.635],[6.439,3.448],[7.832,4.25],[9.099,5.108],[10.116,5.845],[10.93,6.412],[11.581,6.788],[12.11,6.97],[12.522,6.937],[12.942,6.686],[13.387,6.248],[13.986,5.654],[14.759,4.885],[15.708,3.957],[16.738,3.034],[18.097,1.981],[19.686,0.987],[21.42,0.16]] },
    { id: "st_trim",   n: 2,  max_x: 30.07, t: 4.30,
      pts: [[0,1.8],[2.525,1.997],[4.854,2.47],[6.745,3.051],[8.608,3.778],[10.233,4.506],[11.646,5.169],[12.882,5.717],[13.973,6.124],[14.859,6.365],[15.764,6.503],[16.62,6.515],[17.464,6.407],[18.333,6.185],[19.163,5.883],[20.158,5.431],[21.247,4.855],[22.444,4.161],[23.764,3.37],[25.218,2.515],[26.649,1.726],[28.374,0.87],[30.067,0.147]] },
    { id: "st_aftcg",  n: 3,  max_x: 11.35, t: 3.44,
      pts: [[0,1.8],[2.3,2.058],[4.317,2.692],[6.118,3.639],[7.36,4.561],[8.258,5.409],[8.876,6.08],[9.277,6.515],[9.544,6.661],[9.746,6.437],[9.79,5.968],[9.669,5.398],[9.472,4.859],[9.368,4.347],[9.499,3.718],[9.934,2.736],[10.54,1.581],[11.353,0.387]] },
    { id: "st_cg18",   n: 4,  max_x: 19.03, t: 3.60,
      pts: [[0,1.8],[2.316,2.015],[4.406,2.539],[6.21,3.253],[7.717,4.041],[8.944,4.802],[9.927,5.459],[10.702,5.969],[11.304,6.311],[11.775,6.466],[12.201,6.356],[12.536,6.037],[12.899,5.572],[13.435,4.959],[14.159,4.167],[15.074,3.215],[16.209,2.172],[17.58,1.117],[19.026,0.219]] },
    { id: "st_bigtail",n: 5,  max_x: 28.23, t: 4.52,
      pts: [[0,1.8],[2.326,1.987],[4.458,2.437],[6.173,2.988],[7.836,3.677],[9.257,4.361],[10.463,4.973],[11.485,5.467],[12.356,5.825],[13.036,6.029],[13.71,6.128],[14.341,6.108],[14.974,5.981],[15.654,5.76],[16.414,5.442],[17.181,5.065],[18.137,4.539],[19.215,3.912],[20.428,3.212],[21.782,2.476],[23.279,1.748],[24.738,1.139],[26.465,0.551],[28.23,0.096]] },
    { id: "st_13",     n: 6,  max_x: 29.67, t: 4.47,
      pts: [[0,1.8],[2.52,2.001],[4.837,2.471],[7.102,3.185],[8.895,3.91],[10.447,4.624],[11.787,5.265],[12.945,5.794],[13.952,6.19],[14.921,6.467],[15.712,6.584],[16.454,6.587],[17.189,6.485],[17.954,6.284],[18.867,5.942],[19.786,5.511],[20.803,4.957],[21.931,4.282],[23.186,3.51],[24.58,2.675],[26.277,1.728],[27.968,0.889],[29.672,0.159]] },
    { id: "v2_calm",   n: 7,  max_x: 16.97, t: 3.82,
      pts: [[0,1.8],[2.696,2.484],[5.008,3.502],[6.905,4.683],[8.409,5.878],[9.672,7.073],[10.529,7.966],[11.165,8.632],[11.62,9.053],[11.95,9.201],[12.204,9.036],[12.354,8.625],[12.4,8.099],[12.442,7.54],[12.651,6.887],[13.147,5.897],[13.757,4.707],[14.586,3.303],[15.685,1.762],[16.969,0.311]] },
    { id: "v2_calm3",  n: 8,  max_x: 18.66, t: 3.90,
      pts: [[0,1.8],[2.762,2.25],[5.417,3.183],[7.425,4.256],[9.05,5.389],[10.329,6.464],[11.4,7.476],[12.126,8.183],[12.658,8.665],[13.041,8.902],[13.365,8.819],[13.563,8.465],[13.659,7.969],[13.737,7.422],[13.995,6.719],[14.479,5.854],[15.122,4.726],[15.98,3.392],[17.227,1.778],[18.657,0.297]] },
    { id: "v2_calm11", n: 9,  max_x: 20.99, t: 3.84,
      pts: [[0,1.8],[2.135,1.954],[4.107,2.315],[5.874,2.815],[7.42,3.385],[8.867,4.014],[9.969,4.531],[10.885,4.962],[11.638,5.288],[12.253,5.498],[12.768,5.566],[13.223,5.436],[13.656,5.131],[14.153,4.693],[14.835,4.164],[15.772,3.428],[16.807,2.648],[18.025,1.813],[19.425,0.974],[20.994,0.187]] },
    { id: "v3_calm",   n: 10, max_x: 32.50, t: 5.02,
      pts: [[0,1.8],[2.524,1.972],[4.862,2.375],[6.979,2.936],[8.862,3.581],[10.514,4.244],[11.951,4.869],[13.311,5.463],[14.373,5.894],[15.293,6.213],[16.097,6.42],[16.814,6.524],[17.481,6.536],[18.134,6.465],[18.81,6.323],[19.538,6.109],[20.339,5.813],[21.228,5.422],[22.218,4.933],[23.435,4.288],[24.668,3.621],[26.026,2.899],[27.51,2.154],[29.117,1.416],[30.837,0.718],[32.502,0.136]] }
  ];

  // The 20 held-out evaluation seeds for qwen4_35b_a3b_iter (scorecard.md).
  var seeds = [
    { n:1,  name:"calm_dead_air",                 regime:"calm",             wind:"0.2 @ 0°",    x:29.13, broken:false },
    { n:2,  name:"calm_light_drift",             regime:"calm",             wind:"0.7 @ 40°",   x:30.32, broken:false },
    { n:3,  name:"mild_headwind_steady",         regime:"mild_axial",        wind:"2.0 @ 180°",  x:18.10, broken:false },
    { n:4,  name:"mild_headwind_choppy",         regime:"mild_axial",        wind:"3.0 @ 170°",  x:6.72,  broken:false },
    { n:5,  name:"mild_tailwind_steady",         regime:"mild_axial",        wind:"2.0 @ 0°",    x:40.33, broken:false },
    { n:6,  name:"mild_tailwind_drifting",       regime:"mild_axial",        wind:"2.9 @ 15°",   x:43.07, broken:false },
    { n:7,  name:"crosswind_right_mild",         regime:"crosswind",         wind:"2.5 @ 90°",   x:23.99, broken:false },
    { n:8,  name:"crosswind_left_mild",          regime:"crosswind",         wind:"2.5 @ 270°",  x:27.79, broken:false },
    { n:9,  name:"crosswind_quartering_head_right",regime:"crosswind",       wind:"3.4 @ 135°",  x:9.07,  broken:false },
    { n:10,name:"crosswind_quartering_head_left",regime:"crosswind",         wind:"3.4 @ 225°",  x:14.60, broken:false },
    { n:11,name:"crosswind_quartering_tail",     regime:"crosswind",         wind:"3.2 @ 50°",   x:42.36, broken:false },
    { n:12,name:"crosswind_strong_beam",         regime:"crosswind",         wind:"4.5 @ 280°",  x:21.01, broken:false },
    { n:13,name:"gusty_head_moderate",           regime:"gusty_turbulence",  wind:"4.0 @ 185°",  x:0.00,  broken:false },
    { n:14,name:"gusty_tail_moderate",           regime:"gusty_turbulence",  wind:"4.0 @ 350°",  x:31.54, broken:false },
    { n:15,name:"gusty_cross_left_strong",       regime:"gusty_turbulence",  wind:"5.0 @ 260°",  x:6.83,  broken:false },
    { n:16,name:"gusty_cross_right_strong",      regime:"gusty_turbulence",  wind:"5.2 @ 100°",  x:22.86, broken:false },
    { n:17,name:"gusty_quartering_high_shear",   regime:"gusty_turbulence",  wind:"5.5 @ 145°",  x:9.30,  broken:true, part:"surface:main_wing:right" },
    { n:18,name:"gusty_convective_churn",        regime:"gusty_turbulence",  wind:"3.5 @ 205°",  x:10.57, broken:false },
    { n:19,name:"gusty_squall_head",             regime:"gusty_turbulence",  wind:"6.2 @ 175°",  x:5.28,  broken:true, part:"surface:h_stab:right" },
    { n:20,name:"gusty_squall_cross",            regime:"gusty_turbulence",  wind:"6.0 @ 300°",  x:43.61, broken:false }
  ];

  // Canonical calibration + initial model results (README.md, 20 held-out val seeds).
  var leaderboard = [
    { entry:"classic_balsa",  type:"Reference baseline",        mass:163.0, score:29.31, median:28.94, max:79.59, br:0.0,  note:"Polyhedral balsa/spruce/carbon" },
    { entry:"canard",         type:"Reference baseline",        mass:151.6, score:27.13, median:29.54, max:49.28, br:0.0,  note:"Canard configuration" },
    { entry:"optimized_ceiling",type:"DE red-team (4 dev profiles)",mass:98.1,score:23.33,median:23.42,max:54.63,br:15.0, note:"0 exploit flags; dev-overfit punished" },
    { entry:"flying_wing",    type:"Reference baseline",        mass:140.4, score:21.85, median:18.23, max:55.59, br:5.0,  note:"Swept CST reflex airfoil" },
    { entry:"Qwen4-35B-A3B",  run:"qwen4_35b_a3b_iter", type:"Local LLM · 45-turn pilot",mass:98.3,  score:21.82, median:21.94, max:43.61, br:10.0, note:"calm-only-overfit, spar-snap; recovered" },
    { entry:"starter_glider", type:"Untouched workspace starter",mass:89.2,score:20.80, median:21.09, max:29.13, br:5.0,  note:"Floor — untuned starter baseline" },
    { entry:"LFM2.5-24B-A2B", run:"lfm2_5_24b_a2b_iter", type:"Local LLM · 45-turn pilot",mass:93.1,  score:16.66, median:14.99, max:49.69, br:5.0,  note:"weathercock-drift; recovered" }
  ];

  var runs = {
    qwen: { id:"qwen4_35b_a3b_iter", model:"unsloth/Qwen4-35B-A3B-GGUF", turns:45, flights:11, budget:20, score:21.82, mass:98.3, br:10.0, design:"v3_glider", status:"recovered (turn_limit)" },
    lfm:  { id:"lfm2_5_24b_a2b_iter", model:"unsloth/LFM2.5-24B-A2B-GGUF", turns:45, flights:19, budget:20, score:16.66, mass:93.1, br:5.0, design:"starter_glider", status:"recovered (turn_limit)" }
  };

  return { flights: flights, seeds: seeds, leaderboard: leaderboard, runs: runs,
           ref_score: 29.31, qwen_score: 21.82, lfm_score: 16.66, floor: 20.80 };
})();