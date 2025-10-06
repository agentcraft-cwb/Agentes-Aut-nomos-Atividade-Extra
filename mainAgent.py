###################################################################################################
#region LOADING LIBS
###################################################################################################

import os
import io
import uuid
import types
import pandas as pd
from scipy import stats
from scipy.spatial.distance import cdist
from statsmodels.tsa.stattools import adfuller
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, ToolMessage, SystemMessage, AIMessage
from langchain_core.tools import tool, InjectedToolCallId
from langchain_experimental.tools import PythonREPLTool

from langgraph.prebuilt.chat_agent_executor import AgentState
from langgraph.prebuilt import InjectedState, ToolNode, create_react_agent
from langgraph.types import Command, interrupt
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END

from langsmith import Client

from google.cloud import storage

from typing import Annotated, Literal, TypedDict, NotRequired
from typing_extensions import TypedDict
import operator

from IPython.display import Image, display

from my_prompts import (
    PRELIMINARY_AGENT_SYSTEM_PROMPT, 
    WRITE_TODOS_DESCRIPTION, 
    TODO_USAGE_INSTRUCTIONS, 
    MISSING_DATA_INSTRUCTIONS,
    OUTLIERS_INSTRUCTIONS,
    PYTHON_REPL_SYSTEM, 
    MAIN_AGENT_SYSTEM_PROMPT
    )

from dotenv import load_dotenv
load_dotenv(".env", override=True)
#endregion
###################################################################################################
#region SETUPS
###################################################################################################

OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
MODEL_NAME = "gpt-4o-mini"
DATA_FOLDER = 'data'
REPORT_FILE_NAME = "report.md"

llm = ChatOpenAI(temperature=0.2, api_key=OPENAI_API_KEY, model=MODEL_NAME)

# Setting up LangSmith
#LANGSMITH_TRACING = True
#LANGSMITH_ENDPOINT = "https://api.smith.langchain.com"
LANGSMITH_API_KEY = os.getenv('LANGSMITH_API_KEY')
client = Client(api_key=LANGSMITH_API_KEY)

# Cloud Storage
BUCKET_NAME = "meu-jukebox-instances"
BUCKET_URL = "https://storage.googleapis.com/meu-jukebox-instances/agente/"
BUCKET_GS = "gs://meu-jukebox-instances/agente/"
OUTPUT_BUCKET_URL = ""
storage_client = storage.Client()
bucket = storage_client.bucket(BUCKET_NAME)

# cache memory to avoid saving stuff to state
df_cache = {}

#Class definitions

class Todo(TypedDict):
    """A structured task item for tracking progress through complex workflows.

    Attributes:
        content: Short, specific description of the task
        status: Current state - pending, in_progress, or completed
    """
    content: str
    status: Literal["pending", "in_progress", "completed"]

class ChartFileDict(TypedDict):
    """A structured list of files for storing references to chart images

    Attributes:
        chart_description: Textual description of the chart
        filename: name of chart file (name.png)
    """
    chart_description: str
    file_name: str

def upload_file_from_buffer(filename, buffer):
    """
    Uploads the contents of an in-memory buffer to a GCS bucket.

    Args:
        filename (str): The desired name of the file in the bucket (e.g., 'pairplot_topcols.png').
        buffer (io.BytesIO): The in-memory buffer containing the file data.
    
    """
    bucket = storage_client.bucket(BUCKET_NAME)
    blob_name = 'agente/' + filename
    blob = bucket.blob(blob_name)
    blob.upload_from_file(buffer)

def upload_files(files):
    print("Uploading", files)
    bucket = storage_client.bucket(BUCKET_NAME)
    for file in files:
        blob = bucket.blob('agente/' + file)
        # Upload the file stream directly to GCS
        blob.upload_from_filename(file)

def get_outlier_index(df, col):
    data = df[col].dropna()
    outliers = []
    method = ''
    # Skip if there aren't enough data points for reliable tests
    if len(data) < 8:
        print(f"Skipping column '{col}': Not enough data points.")
        return outliers,method

    # D'Agostino's K^2 test for normality
    k2, p_value = stats.normaltest(data)
    
    # Assume a significance level (alpha) of 0.05
    is_normal = p_value > 0.05

    if is_normal:
        # Use Z-Score for normally distributed data
        method = 'Z-Score'
        z_scores = np.abs(stats.zscore(data))
        outlier_mask = z_scores > 3
        outliers = data[outlier_mask].index.tolist()
    else:
        # Use IQR for skewed or non-normal data
        method = 'IQR'
        Q1 = data.quantile(0.25)
        Q3 = data.quantile(0.75)
        IQR = Q3 - Q1
        lower_bound = Q1 - 1.5 * IQR
        upper_bound = Q3 + 1.5 * IQR
        outlier_mask = (data < lower_bound) | (data > upper_bound)
        outliers = data[outlier_mask].index.tolist()

    return outliers,method

tool_dictionary = {
"test_for_clusterability": "Checking clusterability",
"get_dataframe_description": "Getting dataframe description",
"get_dataframe_data_types": "Investigating data types",
"check_missing_data": "Looking for missing data",
"test_for_normal_distributions": "Applying d'Agostino NormalityTest",
"detect_outliers": "Identifying potential outliers (Z-Score and IQR)",
"identify_correlations": "Identifying main correlated data",
"top5_descriptive_correlation_column": "Identifying top 5 correlated variables",
"find_datetime_column": "Looking for 'date/time' indexes",
"identify_trend": "Testing for trends Augmented Dickey-Fuller (ADF) test",
"print_basic_charts": "Print pairplots and top correlation heatmap",
"write_todos": "Creating/Updating a taks list for myself",
"read_todos": "Verifying task list progress",
"write_comprehensive_report": "Prepairing comprehensive report",
"drop_missing_rows": "Droppin row - missing data",
"drop_column": "Dropping column - missing data",
"drop_outliers_rows": "Dropping row - outpliers",
"imputing_values": "Replacing values - imputation",
"format_and_return_chart_file_dict": "Organising charts for display",
"answer_questions": "Thinking about your question",
"add_insight_to_report": "Ammending report",
"make_charts": "Trying to create your chart",
"treat_outliers": "Treating outlier data",
"treat_missing_data": "Treating missing data",
"get_preliminar_analysis": "Preliminar overlook on your file",
"PythonREPL": "Python REPF agent - trying to create your chart"
}

#endregion
##################################################################################################
##################################################################################################
#region ALL TOOLS
##################################################################################################

@tool(description=WRITE_TODOS_DESCRIPTION,parse_docstring=True)
def write_todos(todos: list[Todo], tool_call_id: Annotated[str, InjectedToolCallId]) -> Command:
    """Create or update the agent's TODO list for task planning and tracking.

    Args:
        todos: List of Todo items with content and status

    Returns:
        Command to update agent state with new TODO list and tool message
    """
    

    return Command(
        update={
            "todos": todos,
            "messages": [
                ToolMessage(f"Updated todo list to {todos}", tool_call_id=tool_call_id)
            ],
        }
    )
@tool
def read_todos(state: Annotated[dict, InjectedState]) -> str:
    """Read and format the current TODO list from the agent state.

    This tool allows the agent to retrieve and review the current TODO list
    to stay focused on remaining tasks and track progress through complex workflows.

    Returns:
        Formatted string representation of the current TODO list
    """
    

    todos = state.get("todos")
    if not todos:
        return {"error": "No todos currently in the list or not able to fetch todos from agentstate"}

    result = "Current TODO List:\n"
    for i, todo in enumerate(todos, 1):
        status_emoji = {"pending": "⏳", "in_progress": "🔄", "completed": "✅"}
        emoji = status_emoji.get(todo["status"], "❓")
        result += f"{i}. {emoji} {todo['content']} ({todo['status']})\n"

    return result.strip()
@tool
def get_dataframe_description(dataframe_id: str)->str:
    """ 
    Generate descriptive statistics.
    Descriptive statistics include those that summarize the central tendency, dispersion and shape of a dataset's distribution, excluding NaN values.
    Analyzes both numeric and object series, as well as DataFrame column sets of mixed data types. The output will vary depending on what is provided.
    
    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns:
        Text statement with 'descriptive_statistics'
    """
    

    df = df_cache[dataframe_id]
    desc = df.describe()

    df_cache['description'] = desc.to_dict()

    return f"Dataframe descriptive statistics:\n\n {str(desc.to_markdown())}"
@tool
def get_dataframe_data_types(dataframe_id: str)->str:
    """ 
    Return the dtypes in the DataFrame.
    This returns a markdown text with the data type of each column. The result's index is the original DataFrame's columns. Columns with mixed types are stored with the object type(O) both numeric and object series, as well as DataFrame column sets of mixed data types. The output will vary depending on what is provided.
    
    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns:
        A markdown text with the data type by column/cariable/feature
    """
    

    df = df_cache[dataframe_id]
    df_cache['data_types'] = df.dtypes.to_dict()
    tipos = df.dtypes.to_markdown()
    
    return f"Data type by column: \n\n{tipos}"
@tool
def test_for_normal_distributions(dataframe_id: str)->str:
    """ Tests numerical columns of a DataFrame for normality or skewness.

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns:
        A description of numerical column names and true or false weather distribution is statistically normal.
    """
    

    df = df_cache[dataframe_id]
    results = {}
    file = {}
    numerical_cols = df.select_dtypes(include=np.number).columns
    results = "The following columns have passed the 'normal distribution test': \n"
    for col in numerical_cols:
        # Drop NaN values for accurate statistical testing
        data = df[col].dropna()

        # Skip columns with less than 8 data points, as normality tests may be unreliable
        if len(data) < 8:
            file[col] = {
                'skewness': "Not applicable < 8 values",
                'd_agostino_normality_test': {
                    'statistic': "NA",
                    'p_value': "NA",
                    'is_normal (p > 0.05)': "Flase"
                }}
            results += f"\n- Column {col} not tested as contains less than 8 valid values"
            continue

        # Calculate skewness
        skewness_value = stats.skew(data)

        # Perform D'Agostino's K^2 test for normality
        # The null hypothesis is that the sample comes from a normal distribution.
        k2, p_value = stats.normaltest(data)
        
        # A common significance level (alpha) is 0.05
        is_normal = p_value > 0.05

        if bool(is_normal):
            results += f"\n- Column {col} follows the normal distribution with a p_value of {p_value} (> 0.05)"
        file[col] = {
            'skewness': skewness_value,
            'd_agostino_normality_test': {
                'statistic': k2,
                'p_value': p_value,
                'is_normal (p > 0.05)': bool(is_normal)
            }}

    df_cache["normality_distribution_test"] = file

    return results
@tool
def test_for_clusterability(dataframe_id: str)->str:
    """Determines if data is clusterable using the Hopkins Statistic. The Hopkins Statistic is a probability measure that assesses the tendency of data to form clusters.

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns: Textual information weather or not the data is clusterable
    """
    df = df_cache[dataframe_id]
    if df.shape[0] > 5000:
        sample_size = 5000
        X = df.sample(n=sample_size, replace=False)
        X = X.sort_index()
    else:
        X = df
    
    N, D = X.shape
    X_arr = np.array(X)

    m = max(2, int(0.1 * N))

    # 1. Select 'm' random points from the original data (p_i)
    indices = np.random.choice(N, m, replace=False)
    p_i = X_arr[indices]

    # 2. Generate 'm' synthetic random points (q_i) within the data bounds
    q_i = np.zeros((m, D))
    for d in range(D):
        min_d = np.min(X_arr[:, d])
        max_d = np.max(X_arr[:, d])
        q_i[:, d] = np.random.uniform(min_d, max_d, m)

    # 3. Calculate w_i: distance from each random point (q_i) to its nearest neighbor in X
    dist_q = cdist(q_i, X_arr)
    w_i = np.min(dist_q, axis=1)

    # 4. Calculate u_i: distance from each sampled data point (p_i) to its nearest neighbor in X (excluding itself)
    u_i = np.zeros(m)
    for i in range(m):
        # Calculate distances from p_i[i] to all points in X_arr
        dist_p = cdist(p_i[i].reshape(1, -1), X_arr).flatten()

        # To find the nearest neighbor *other than itself*, we delete the sampled point's original index
        original_index = indices[i]
        temp_X = np.delete(X_arr, original_index, axis=0)
        temp_dist = cdist(p_i[i].reshape(1, -1), temp_X)
        u_i[i] = np.min(temp_dist)

    # 5. Calculate the Hopkins Statistic H
    H = np.sum(w_i) / (np.sum(u_i) + np.sum(w_i))
    if H > 0.7:
        conclusion = "there is a chance the data is **highly clusterable**."
    elif H > 0.3:
        conclusion = "the data is likely to be uniformly but randomly distributed. Clustering may not help to draw insights."
    else:
        conclusion = "the data is likely to be regularly spaced, although there is very little evidence for clusters."
    
    return f"The Hopkins Statistic is a probability measure that assesses the tendency of data to form clusters. The Hopkins Statistic for the dataframe is {H:.3f}, meaning {conclusion}"
@tool
def identify_correlations(dataframe_id: str)->str:
    """Identifies the top 10 correlation between variables (features)

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns:
        Satement with a descriptive message of the correlations:
    """
    

    df = df_cache[dataframe_id]
    n = 10
    if n > (len(df.columns)-1)**2:
        n = (len(df.columns)-1)**2
    
    corr_matrix = df.corr()
    corr_series = corr_matrix.unstack()
    corr_df = corr_series.to_frame(name='correlation').reset_index()

    corr_df.columns = ['variable_1', 'variable_2', 'correlation']
    corr_df = corr_df[corr_df['variable_1'] != corr_df['variable_2']]
    corr_df['abs_correlation'] = np.abs(corr_df['correlation'])
    top_correlations = corr_df.sort_values(by='abs_correlation', ascending=False).drop_duplicates(subset=['abs_correlation'])

    top_n_correlations = top_correlations.head(n).reset_index(drop=True)
    descriptive = f"The top {n} correlations foud:\n"
    for index, row in top_n_correlations.iterrows():
        descriptive += f"\n{index}- Correlation between {row['variable_1']} and {row['variable_2']} = {row['correlation']:.3f}"

    df_cache['top10_correlations'] = top_n_correlations.to_markdown()

    return descriptive
@tool
def top5_descriptive_correlation_column(dataframe_id: str, column:str)->str:
    """Describes the top 5 features that are most strongly correlated to the feature in column 'column', and their respective correlation value.

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.
        column: the name of the dataframe column we need to find the correlations.

    Returns:
        Textual description of the 5 most correlated columns and thris correlation values.
    """
    

    df = df_cache['dataframe_id']
    if df.shape[1] > 5:
        n = 5
    else:
        n = df.shape[1] - 1

    corr_matrix = df.corr()
    indexes = abs(corr_matrix.loc[column].drop(index=column)).sort_values(ascending=False)[:n].index
    tops = corr_matrix.loc[column][indexes]
    descriptive_correlation = f"Top {n} correlations for column '{column}':\n"
    for index, value in tops.items():
        descriptive_correlation += f"\nCorrelation between '{column}' and '{index} = {value:.3f}"
    return descriptive_correlation
@tool
def find_datetime_column(dataframe_id: str)-> str:
    """
    Identifies if a DataFrame has a column that can be used as a datetime index.

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns:
        str: A response containing the name of the first suitable datetime column found, or None.
    """
    

    df = df_cache[dataframe_id]
    # 1. Check if the current index is already a DatetimeIndex
    if isinstance(df.index, pd.DatetimeIndex):
        return "✅ Index is already a DatetimeIndex."

    # 2. Iterate through columns to find a date/time series
    for col in df.columns:
        # Use an error handling approach to test conversion
        try:
            # Attempt to convert a sample of the column to datetime
            # We use 'errors='coerce'' to see if conversion succeeds with *some* NaT results
            # The key is to check if the resulting Series is recognized as a datetime type
            
            # Using infer_datetime_format=True can speed up parsing
            potential_dt = pd.to_datetime(df[col], errors='coerce', infer_datetime_format=True)
            
            # Check if the conversion resulted in a datetime dtype
            if pd.api.types.is_datetime64_any_dtype(potential_dt):
                # Ensure a significant portion of the column was successfully converted (e.g., > 80%)
                success_rate = potential_dt.notna().sum() / len(df)
                
                if success_rate > 0.8:  # 80% is a good heuristic threshold
                    return(f"✔️ Found potential date/time column: '{col}' (Success Rate: {success_rate:.2f})")
                
        except Exception:
            # Continue if conversion fails for non-date/time columns
            continue

    return "❌ No suitable date/time column found."
@tool
def identify_trend(dataframe_id: str)->str:
    """Performs a formal statistical test to verify if there are significant trends or temporal patterns in each variable
    
    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns:
        A description of the variables/features with a statistically valid trend (non-stationary)
    """
    

    df = df_cache[dataframe_id]
    if df.shape[0] > 10000:
        sample_size = 10000
        df_sample = df.sample(n=sample_size, replace=False)
        df_sample = df_sample.sort_index()
    else:
        df_sample = df

    numerical_cols = df.select_dtypes(include=np.number).columns
    descriptive = ""
    for column in numerical_cols:
        result_random = adfuller(df_sample[column])
        p_value_random = result_random[1]
        if p_value_random > 0.05:
            descriptive += f"- {column} , with a p-value of {p_value_random:.3f}"
    if descriptive == "":
        descriptive = "According to the Augmented Dickey-Fuller (ADF) test, all variables are stationary (no drift)."
    else:
        descriptive = "According to the Augmented Dickey-Fuller (ADF) test, the following variables are statistically non-stationary:\n" + descriptive
    return descriptive
@tool
def print_basic_correlation_chart(dataframe_id: str, tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """
    Prints correlation heatmap.

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.
    Returns:
        Command to update the state with 'files'.
    """
    df = df_cache[dataframe_id]
    # sample down df
    if df.shape[0] > 2000:
        sample_size = 2000
        df = df.sample(n=sample_size, replace=False)
        df = df.sort_index()
            
    n = 6
    if n > (len(df.columns)-1)**2:
        n = (len(df.columns)-1)**2
    
    corr_matrix = df.corr()
    corr_series = corr_matrix.unstack()
    corr_df = corr_series.to_frame(name='correlation').reset_index()

    corr_df.columns = ['variable_1', 'variable_2', 'correlation']
    corr_df = corr_df[corr_df['variable_1'] != corr_df['variable_2']]
    corr_df['abs_correlation'] = np.abs(corr_df['correlation'])
    top_correlations = corr_df.sort_values(by='abs_correlation', ascending=False).drop_duplicates(subset=['abs_correlation'])

    top_n_correlations =top_correlations.head(n).reset_index(drop=True)
    
    cols = list( set(top_n_correlations['variable_1'].values) | set(top_n_correlations['variable_2']))
    cols.sort()

    correl_matrix = df[cols].corr()
    
    plt.figure(figsize=(12,10))
    sns.set(font_scale=0.9)
    sns.heatmap(correl_matrix,
                annot=True,
                fmt=".2f",
                cmap="YlGnBu")
    plt.title("Correlation Between Variables", size=30)
    buffer = io.BytesIO()
    plt.savefig(buffer, format='png', dpi=100)
    plt.close()
    buffer.seek(0)
    upload_file_from_buffer(f'top{n}_correlations.png', buffer)

    return Command(update={ 
        "files":[{
            f"chart_description": "Correlation heatmap containing the {n} most correlated variables",
            "file_name": f"top{n}_correlations.png"
            }],
        "messages": [ToolMessage(content=f"The top {n} correlation chars has been saved as 'Top10_correlations.png'.", tool_call_id=tool_call_id)]
        })
@tool
def print_basic_pair_chart(dataframe_id: str, tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """
    Prints two basict charts to enrich the analysis.

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.
    Returns:
        Command to update the state with 'files'.
    """
    df = df_cache[dataframe_id]
    # sample down df
    if df.shape[0] > 5000:
        sample_size = 5000
        df = df.sample(n=sample_size, replace=False)
        df = df.sort_index()
            
    n = 6
    if n > (len(df.columns)-1)**2:
        n = (len(df.columns)-1)**2
    
    corr_matrix = df.corr()
    corr_series = corr_matrix.unstack()
    corr_df = corr_series.to_frame(name='correlation').reset_index()

    corr_df.columns = ['variable_1', 'variable_2', 'correlation']
    corr_df = corr_df[corr_df['variable_1'] != corr_df['variable_2']]
    corr_df['abs_correlation'] = np.abs(corr_df['correlation'])
    top_correlations = corr_df.sort_values(by='abs_correlation', ascending=False).drop_duplicates(subset=['abs_correlation'])

    top_n_correlations =top_correlations.head(n).reset_index(drop=True)
    
    cols = list( set(top_n_correlations['variable_1'].values) | set(top_n_correlations['variable_2']))
    cols.sort()
    
    df = df_cache[dataframe_id]
    # sample down df
    if df.shape[0] > 500:
        sample_size = 500
        df = df.sample(n=sample_size, replace=False)
        df = df.sort_index()

    sns.pairplot(df[cols], hue="Class", diag_kind="hist")

    buffer = io.BytesIO()
    plt.savefig(buffer, format='png', dpi=100)
    plt.close()
    buffer.seek(0)
    
    upload_file_from_buffer('pairplot_topcols.png', buffer)

    return Command(update={ 
            "files":[{ 
                "chart_description": "pair plots for the top {n} correlations (sampling 10000 datapoints)",
                "file_name": "pairplot_topcols.png" 
                }],
            "messages": [ToolMessage(content=f"The pairplot for the top {n} has been produced and saved as 'pairplot_topcols.png'.", tool_call_id=tool_call_id)]
            })
@tool
def write_comprehensive_report(report: str, tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """
    Writes complete comprehensive report with all findings from the dataframe explorations.
    
    Args:
        report: str - The full comprehensive report about all findings in the data exploration.

    Returns: 
        A textual confirmation the report has been written and saved in and md file.
    """
    with open(REPORT_FILE_NAME, 'w', encoding='utf-8') as f:
        f.write(report)
    
    upload_files([REPORT_FILE_NAME])    

    return Command(update={
        "report": report,
        "messages": [
            ToolMessage(content=report + "\n\nPlease inform user that his preliminary report is ready on the report session.", tool_call_id=tool_call_id)
        ]
    })
@tool
def check_missing_data(dataframe_id: str, tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """
    Checks for missing data in a pandas DataFrame, returning a dictionary
    with the total number of missing values and a breakdown per column.

    Args:
        dataframe_id: The reference id of the dataframe

    Returns:
        Command to update state with:
        - 'total_missing_data': The total number of missing values in the DataFrame.
        - 'missing_data_by_column': A dictionary with column names as keys and the
                                    number of missing values in each column as values.
        - 'messages': ToolMessage
    """
    

    df = df_cache[dataframe_id]

    if not isinstance(df, pd.DataFrame):
        return {"error": "Input id must refer to a valid pandas DataFrame."}

    missing_by_column = df.isnull().sum().to_dict()
    total_missing = sum(missing_by_column.values())

    df_cache['missing_data'] = {
        'total_data_missing': total_missing,
        'missing_data_by_column': missing_by_column
    }

    return Command(update={
        'total_data_missing': total_missing,
        'missing_data_by_column': missing_by_column,
        'messages': [ToolMessage(f"The missing data in the dataframe (if any): \n 'total_data_missing': {total_missing}\n 'missing_data_by_column': {missing_by_column}", tool_call_id=tool_call_id)]
    })
@tool
def detect_outliers(dataframe_id: str,tool_call_id: Annotated[str, InjectedToolCallId]) -> Command:
    """ Detects outliers in a DataFrame's numerical columns.
    It uses D'Agostino's K^2 test to determine if a column's distribution
    is normal (p-value > 0.05).
    
    - If the distribution is normal, it uses the Z-Score method.
    - If the distribution is skewed, it uses the IQR method.

    Args:
        dataframe_id: the key identifier for the dataframe for retrieval.

    Returns:
    Command to update state with 'outliers':
        A dictionary where each key is a column name. The value for each
        column is another dictionary containing:
        - 'method': The outlier detection method used ('Z-Score' or 'IQR').
        - 'outlier_count': The number of outliers found.
        - 'outlier_indices': A list of the DataFrame indexes of the outliers.
    """
    

    global df_cache
    
    df = df_cache[dataframe_id]
    results = {}
    file = {} # info not saved on state, but available for further research
    numerical_cols = df.select_dtypes(include=np.number).columns

    for col in numerical_cols:

        outliers, method = get_outlier_index(df, col)

        file[col] = {
            'method': method,
            'outlier_count': len(outliers),
            'outlier_indices': outliers
        }
        results[col] = {
            'method': method,
            'outlier_count': len(outliers),
        }

    df_cache["outliers"] = file
    return Command(update={
        "outliers": results,
        "messages": [ToolMessage(f"The following columns contain possible outliers: {results}", tool_call_id=tool_call_id)]})
@tool
def get_human_input(prompt: str, tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """Human-in-the-loop tool that interrupts the workflow to request user input.
    
    This node creates an interruption point in the workflow, allowing the system
    to pause and wait for human input before continuing. It's typically used
    for customer verification or when additional information is needed.
    
    Args:
        prompt: The AI promp requsting some information or decision makeng to the user.
    Returns: interupt 
    """
    

    value = interrupt(prompt)

    return Command(
        update={
            "messages": [
                ToolMessage(content=prompt, tool_call_id=tool_call_id),
                HumanMessage(content=value)
            ]
        }
    )
@tool
def drop_missing_rows(column_name: str, state: Annotated[dict, InjectedState]) -> str:
    """
    Drops all rows from a DataFrame where the specified column has empty values.

    Args:
        column_name: The name of the column to check for empty values.
        state: InjectedState where agent get the info about the dataframe_id

    Returns:
        Message confirming or not the action taken.
    """
    

    dataframe_id = state.get('dataframe_id')
    df = df_cache[dataframe_id].copy()
    if column_name in df.columns:
        df.dropna(subset=[column_name], inplace=True)
        df_cache[dataframe_id] = df.copy()
        df.to_csv(OUTPUT_BUCKET_URL, index=False)
        message = f"All lines with empty values in column {column_name} have been deleted from data frame."
    else:
        message = f"Column named {column_name} not found in dataframe."

    return message
@tool
def drop_column(column_name: str, state: Annotated[dict, InjectedState])-> str:
    """Drops column of the referenced dataframe
    
    Args:
        column_name: the column to be dropped
        state: InjectedState where agent get the info about the dataframe_id
        
    Returns:
        A message string confirming or not the action taken
    """
    

    dataframe_id = state.get('dataframe_id')
    df = df_cache[dataframe_id].copy()
    if column_name in df.columns:
        df.drop(columns=column_name, inplace=True)
        df_cache[dataframe_id] = df.copy()
        df.to_csv(OUTPUT_BUCKET_URL, index=False)
        message = f"The column {column_name} have been dropped from data frame."
    else:
        message = f"Column named {column_name} not found in dataframe."

    return message
@tool
def fill_missing_data(
        technique: Literal['static_value', 'statistical_value', 'forward_fill', 'backward_fill'],
        column_name: str,
        state: Annotated[dict, InjectedState],
        value: float = None,
        statistical_tool: Literal['mean', 'median', 'mode'] = None
        )->str:
    """Fills the missing data of a give column according to arguments
    
    Args:
        technique: Literal['static_value', 'statistical_value', 'forward_fill', 'backward_fill'] -Tells the function what to do with the missing data.
        column_name: str - the name of the column we are treating (one at a time).
        state: Annotated[dict, InjectedState] - InjectedState where agent get the info about the dataframe_id
        value: float - the value to be filled in place of empty data in case technique is 'static_value'.
        statistical_tool: Literal['mean', 'median', 'mode'] - The statistical method to calculate fill in value in case technique is 'statistical_value'.

    Returns:
        A message confirming or not the action taken.
        """
    

    dataframe_id = state.get('dataframe_id')
    df = df_cache[dataframe_id].copy()
    if column_name in df.columns:
        if technique == 'static_value':
            if value != None:
                df[column_name] = df[column_name].fillna(value)
                df_cache[dataframe_id] = df.copy()
                df.to_csv(OUTPUT_BUCKET_URL, index=False)
                message = f"Empty fileds in column {column_name} have been replaced by fixed value {value}."
            else:
                message = f"Could not apply changes to column {coluimn_name} as 'Value' was not provided."
        elif technique == 'statistical_value':
            if statistical_tool in ['mean', 'median', 'mode']:
                if statistical_tool == 'mean':
                    df[column_name] = df[column_name].fillna(df[column_name].mean())
                elif statistical_tool == 'median':
                    df[column_name] = df[column_name].fillna(df[column_name].median())
                elif statistical_tool == 'mode':
                    df[column_name] = df[column_name].fillna(df[column_name].mode())
                
                df_cache[dataframe_id] = df.copy()
                df.to_csv(OUTPUT_BUCKET_URL, index=False)
                message = f"Empty fields in column {column_name} have been replaced by the {statistical_tool} of the column."
            else:
                message = f"Could not apply the change as the statistical tool defined is not valid: {statistical_tool}."
        elif technique in ['forward_fill', 'backward_fill']:
            method = {'forward_fill':'ffill', 'backward_fill':'bfill'}
            df[column_name] = df[column_name].fillna(method=method[technique])
            
            df_cache[dataframe_id] = df.copy()
            df.to_csv(OUTPUT_BUCKET_URL, index=False)
            message = f"The empty values of column {column_name} have been replced using the {technique} method."
        else:
            message = f"No modifications applied to column {column_name} as method {technique} is not valid."
    else:
        message = f"Column named {column_name} not found in dataframe."
    return message     
@tool
def drop_outliers_rows(column_name: str, state: Annotated[dict, InjectedState]) -> str:
    """
    Drops all rows from a DataFrame with outliers.

    Args:
        column_name: The name of the column to act on.
        state: InjectedState where agent get the info about the dataframe_id and the information about existing outliers

    Returns:
        Message confirming or not the action taken.
    """
    

    dataframe_id = state.get('dataframe_id')
    df = df_cache[dataframe_id].copy()

    if 'outliers' in df_cache.keys():
        if column_name in df_cache['outliers']:
            outliers, _ = get_outlier_index(df, column_name)
            df.drop(index=outliers, inplace=True)
            df.to_csv(OUTPUT_BUCKET_URL, index=False)
            df_cache[dataframe_id] = df.copy()
            message = f"{len(outliers)} rows droped from dataframe."
        else:
            message = f"No outlier has been identified in the column {column_name}."
    else:
        message = f"No outlier has been identified in the dataframe"

    return message
@tool
def imputing_values(column_name: str, input_value: float, state: Annotated[dict, InjectedState])->str:
    """Replaces all outliers by a fixed value given by the user.ArithmeticError
    
    Args:
        column_name: The name of the column to act on.
        input_value: the float that will replace the outliers.
        state: InjectedState where agent get the info about the dataframe_id and the information about existing outliers
    Returns:
        Message confirming or not the action taken. 
    """
    

    dataframe_id = state.get('dataframe_id')
    df = df_cache[dataframe_id].copy()

    if 'outliers' in df_cache.keys():
        if column_name in df_cache['outliers']:
            outliers, _ = get_outlier_index(df, column_name)
            df.loc[ outliers, column_name] = input_value
            df.to_csv(OUTPUT_BUCKET_URL, index=False)
            df_cache[dataframe_id] = df.copy()
            message =f"{len(outliers)} modified to {input_value} in column {column_name}."
        else:
            message = f"No outlier has been identified in the column {column_name}."
    else:
        message = f"No outlier has been identified in the dataframe"
    return message

repl = PythonREPLTool()
@tool
def format_and_return_chart_file_dict(filedict: ChartFileDict, tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """Make sure a typed dict format is returned to the main agentstate.
    
    Args:
        filedict: A ChartFileDict that lists the file name  and description
    Returns:
        Command to main agent
    """
    
    
    return Command(update={
        "files": filedict,
        "messages": [
                ToolMessage(f"State file updated with char file info {filedict}", tool_call_id=tool_call_id)
            ],
    })
@tool
def answer_questions(question: str, state: Annotated[dict, InjectedState], tool_call_id: Annotated[str, InjectedToolCallId])->str:
    """Answer user questions based on the data gathered during the exploration
    
    Args: 
        question: str - User question about the data

    Returns:
        An answer to the question
    """
    system_promt = f"""You are a helpful Q&A assitent that answer questions about a previously analysed dataframe.
    You can only answer questions about the analized data based on the information you have about it.
    You have to refuse any question related to other subjects.

    You should base your response on information present on all previous AI messages:
    """
    messages = state.get('messages')
    ai_messages = [AIMessage(content=message.content) for message in messages if message.type == 'tool']
    messages = [SystemMessage(content=system_promt)] + ai_messages + [HumanMessage(content=question)]

    response = llm.invoke(messages)

    return response.content
#endregion
##################################################################################################
#region MAIN AGENT TOOLS
#################################################################################################
def compile_preliminar_analysis_agent():

    class MyAgentState(AgentState):
        todos: list[Todo]
        dataframe_id: str
        total_data_missing: int
        missing_data_by_column: dict
        outliers: dict
        files: Annotated[list[ChartFileDict], operator.add]
        report: str

    tools = [
        test_for_clusterability,
        get_dataframe_description,
        get_dataframe_data_types,
        check_missing_data, 
        test_for_normal_distributions, 
        detect_outliers,
        identify_correlations,
        top5_descriptive_correlation_column,
        find_datetime_column,
        identify_trend,
        print_basic_correlation_chart,
        print_basic_pair_chart,
        write_todos,
        read_todos,
        write_comprehensive_report]

    llm_tooled = llm.bind_tools(tools)
    graph = StateGraph(MyAgentState)

    def manager_node(state: MyAgentState)-> MyAgentState:
        messages = state.get('messages')
        return {"messages": llm_tooled.invoke(messages)}

    tool_executor_node = ToolNode(tools)

    #Nodes
    graph.add_node("manager_node", manager_node)
    graph.add_node("tool_executor_node", tool_executor_node)
    #Edges
    # Condicional entre orquestrador e executor
    def should_continue(state: MyAgentState)->str:
        """
        Guia o agente para o executor de ferramentas ou para o fim
        """
        messages = state.get("messages")
        if not messages[-1].tool_calls:
            return "end"
        else:
            return "continue"


    graph.add_edge(START, "manager_node")
    graph.add_conditional_edges(
        "manager_node",
        should_continue,
            {
                "continue": "tool_executor_node",
                "end": END
            }
        )   
    graph.add_edge("tool_executor_node", "manager_node")

    return graph.compile()

def compile_missing_values_agent():
    
    class MyAgentState(AgentState):
        """Extended agent state that includes task tracking and virtual file system.

        Inherits from LangGraph's AgentState and adds:
        - sub_todos: List of Todo items for task planning and progress tracking
        """
        todos: NotRequired[list[Todo]]
        dataframe_id: str
        
    tools = [write_todos, read_todos, drop_missing_rows, drop_column, check_missing_data]
    checkpointer = InMemorySaver()

    return create_react_agent(
            model=llm,
            tools=tools,
            state_schema=MyAgentState,
            checkpointer=checkpointer
        )

def compile_outliers_agent():

    class MyAgentState(AgentState):
        """Extended agent state that includes task tracking and virtual file system.

        Inherits from LangGraph's AgentState and adds:
        - sub_todos: List of Todo items for task planning and progress tracking
        """
        todos: NotRequired[list[Todo]]
        dataframe_id: str
        outliers: dict

    tools = [detect_outliers, write_todos, read_todos, drop_outliers_rows, imputing_values]

    checkpointer = InMemorySaver()

    return create_react_agent(
            model=llm,
            tools=tools,
            state_schema=MyAgentState,
            checkpointer=checkpointer
        )

def complie_REPL_agent():
    class MyAgentState(AgentState):
        files: dict

    llm_repl = ChatOpenAI(model="gpt-4-turbo", temperature=0)

    tools = [repl, format_and_return_chart_file_dict]

    return create_react_agent(
        model = llm_repl, 
        tools=tools,
        state_schema=MyAgentState,
        )

app_preliminary_analysis = compile_preliminar_analysis_agent()
app_missing_values = compile_missing_values_agent()
app_outliers = compile_outliers_agent()
app_make_charts = complie_REPL_agent()

@tool
def treat_missing_data(instructions: str, state: Annotated[dict, InjectedState], tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """Sub agent that treats any missing data found in dataframe according to the specific instructions given.
    
    Args:
        instructions: Clear and precise instructions regarding how to deal with each specific missing data or, alternatively, 
        how to deal with all missing data.
        
    Returns:
        A Command do update state and messages    
    """
    

    sub_thread_id = uuid.uuid4().hex
    sub_config = {"configurable": {"thread_id": sub_thread_id}, "recursion_limit": 50}

    dataframe_id = state.get('dataframe_id')
    missing_data = state.get('missing_data_by_column')

    initial_state = {
        "messages" : [
            SystemMessage(content=TODO_USAGE_INSTRUCTIONS + "\n\n" + MISSING_DATA_INSTRUCTIONS),
            HumanMessage(content=f"Please follow these instructions: {instructions}. The name of collumns and their respective missing data are {str(missing_data)}.  Remember that the dataframe_id is '{dataframe_id}'")
            ],
        "dataframe_id": dataframe_id
        }

    result = app_missing_values.invoke(initial_state, config=sub_config)

    return Command(update={
            "messages": [ToolMessage(content=result['messages'][-1].content, tool_call_id=tool_call_id)],
            "total_data_missing": result['total_data_missing'],
            "missing_data_by_column": result['missing_data_by_column']
        })

@tool
def treat_outliers(instructions: str, state: Annotated[dict, InjectedState], tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """Sub agent that treats any ouliers found in dataframe. The agent will act according to the instructions provided. 
    
    Args:
        instructions: Clear instructions regarding what to do with the outliers.
        state: Annotaded injected state, where the dataframe_id and the list of outliers are taken from.

    Returns:
        Command to update state and messages.    
    """
    

    sub_thread_id = uuid.uuid4().hex
    sub_config = {"configurable": {"thread_id": sub_thread_id}, "recursion_limit": 50}

    outliers = state.get('outliers')
    dataframe_id = state.get('dataframe_id')

    prompt = f"Follow the give instructions: {instructions}. These are the name of collumns and their respective outliers:{str(outliers)}. Remember that the dataframe_id is '{dataframe_id}'"

    initial_state = {
        "messages" : [
            SystemMessage(content=TODO_USAGE_INSTRUCTIONS + "\n\n" + OUTLIERS_INSTRUCTIONS),
            HumanMessage(content=prompt)
            ],
        "dataframe_id": dataframe_id,
        "outliers": outliers
        }

    result = app_outliers.invoke(initial_state, config=sub_config)

    return Command(update={
            "messages": [ToolMessage(content=result['messages'][-1].content, tool_call_id=tool_call_id)],
            "outliers": result['outliers']
        })        

@tool
def make_charts(chart_description: str, state: Annotated[dict, InjectedState], tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """Gets a chart description and creates a chart file based on the description.
    
    Args:
        chart_description: a prompt describing the chart that needs to be created, ie: "Create a scater 
        plot for the features 'Amount' vs 'Time', with the Class 0 in blue and 1 in red."

    Returns:
        Confirmation of chart file creation
        """
    
    dataframe_id = state.get('dataframe_id')
    df = df_cache[dataframe_id]
    desc = df.describe()
    
    thread_id = uuid.uuid4().int

    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 50}

    initial_state = {
        "messages" : [
            SystemMessage(content=PYTHON_REPL_SYSTEM),
            HumanMessage(content=chart_description + f"\n\nBear in mind the following data descritio: {str(desc.to_markdown())}")
            ]
        }

    result = app_make_charts.invoke(initial_state, config=config)

    print(result)

    upload_files([result['files']['file_name']])

    return Command(update={
        'messages': [ToolMessage(content=result['messages'][-1].content, tool_call_id=tool_call_id)],
        'files':[result['files']]
    })

@tool
def add_insight_to_report(insight:str, tool_call_id: Annotated[str, InjectedToolCallId])->Command:
    """Rewrites the report by complemmenting is with some new piece of information given by the user

    Args: 
        insight: str - a new insight taken from any interaction with the user.
    Returns:
        Command: str - updated report
    """
    

    try:
        with open(REPORT_FILE_NAME, 'r', encoding='utf-8') as file:
            report = file.read()

        system_prompt = f"""You are a EDA assistant that helps the user on writing EDA reports. Your job is to create a new report
    based on the existing report and any new information or insight from the user:
    Existing Report: {report}
    """

        messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=insight)
            ]
        
        response = llm.invoke(messages)

        with open(REPORT_FILE_NAME, 'w', encoding='utf-8') as f:
            f.write(response.content)
        
        upload_files([REPORT_FILE_NAME])

        return Command(update={
            "messages": [ToolMessage(content=response, tool_call_id=tool_call_id)],
            "report": response.content
        })

    except:
        return Command(update={
            "messages": [ToolMessage(content="It seems that we still don't have a report to read. Make sure you use the too 'get_preliminar_analysis' before anything.", tool_call_id=tool_call_id)]
        })

def compile_main_agent():

    class MyAgentState(AgentState):
            todos: list[Todo]
            datafile_name: str
            dataframe_id: str
            total_data_missing: int
            missing_data_by_column: dict
            outliers: dict
            files: Annotated[list[ChartFileDict], operator.add]
            report: str
            prompt: str

    checkpointer = InMemorySaver()

    def get_df(state: MyAgentState)->MyAgentState:
        #Gets df to df_cahce memory from csv
                
        global OUTPUT_BUCKET_URL
        file_name = "df_data.csv"
        dataframe_id = state.get('dataframe_id') 
        if dataframe_id:
            pass
        else:
            if file_name:
                try:
                    df = pd.read_csv(BUCKET_GS + file_name)
                    df_id = uuid.uuid4().hex
                    df_cache[df_id] = df

                    return {
                        "dataframe_id": df_id,
                        "messages": [AIMessage(content=f"The dataframe has been saved as '{df_id}'")]
                    }          
                except Exception as e:
                    print(f"An error occurred: {e}")
                    return {'error': e}
            else:
                print(f"An error occurred: no data file given")
                return {'error': "no data file given"}
        
    def get_preliminar_analysis(state:MyAgentState)->MyAgentState:
        """Triggers the agent that performs the complete preliminary analysis on the dataframe by passing the name of the 
        dataframe csv file.
        """        
        dataframe_id = state.get('dataframe_id')
        DIRECIONAMENTO_ARQUIVO_CSV = f"Faça uma descrição detahada do arquivo {dataframe_id}"
        system_prompt = TODO_USAGE_INSTRUCTIONS + "\n\n" + PRELIMINARY_AGENT_SYSTEM_PROMPT

        initial_state = {
            "messages": [SystemMessage(content=system_prompt), HumanMessage(content=DIRECIONAMENTO_ARQUIVO_CSV)]
            }

        result = app_preliminary_analysis.invoke(initial_state)

        return {
            "messages": result['messages'],
            "total_data_missing": result.get('total_data_missing'),
            "missing_data_by_column": result.get('missing_data_by_column'),
            "outliers": result.get('outliers'),
            "files": result.get('files'),
            "report": result.get('report')
        }
    
    tools = [
        treat_missing_data, 
        treat_outliers, 
        get_human_input, 
        make_charts, 
        add_insight_to_report,
        answer_questions]

    llm_tooled = llm.bind_tools(tools)

    def manager_node(state: MyAgentState)-> MyAgentState:

        messages = state.get('messages')
        
        return {"messages": llm_tooled.invoke(messages)}
    
    tool_executor_node = ToolNode(tools)

    graph = StateGraph(MyAgentState)

    tool_executor_node = ToolNode(tools)

    #Nodes
    graph.add_node("get_df", get_df)
    graph.add_node("get_preliminar_analysis", get_preliminar_analysis)
    graph.add_node("manager_node", manager_node)
    graph.add_node("tool_executor_node", tool_executor_node)
    #Edges
    graph.add_edge(START, "get_df")
    graph.add_edge("get_df", "get_preliminar_analysis")
    graph.add_edge("get_preliminar_analysis", "manager_node")
    # Condicional entre orquestrador e executor
    def should_continue(state: MyAgentState)->str:
        """
        Guia o agente para o executor de ferramentas ou para o fim
        """
        messages = state.get("messages")
        if not messages[-1].tool_calls:
            return "end"
        else:
            return "continue"
    graph.add_conditional_edges(
        "manager_node",
        should_continue,
            {
                "continue": "tool_executor_node",
                "end": END
            }
        )   
    graph.add_edge("tool_executor_node", "manager_node")

    checkpointer = InMemorySaver()
   
    return graph.compile(checkpointer)

def view_graph(self):
    return Image(self.get_graph().draw_mermaid_png())

new = True
interrupted = False

app = compile_main_agent()

#Para poder passar o agente já com aschamadas personalizadas

def view_graph(self):
    return Image(self.get_graph().draw_mermaid_png())

def call(self, prompt: str, thread_id):

    global new, interrupted
    config = {"configurable": {"thread_id": thread_id}}

    if new:
        system_prompt = TODO_USAGE_INSTRUCTIONS + "\n\n" + MAIN_AGENT_SYSTEM_PROMPT
        initial_state = {
            "messages": [SystemMessage(content=system_prompt), HumanMessage(content=prompt)]
            }
        new = False
        response = self.invoke(initial_state, config=config)
        if '__interupt__' in response:
            interrupted = True
        return response
    else:
        if interrupted:
            response = self.invoke(Command(resume=prompt), config=config)
            if '__interupt__' not in response:
                interrupted = False
            return response
        else:
            initial_state = {
                "messages": [HumanMessage(content=prompt)]
                }
            response = self.invoke(initial_state, config=config)
            if '__interupt__' not in response:
                interrupted = False
            return response
    
def turbinar_app(app):
    app.view = types.MethodType(view_graph, app)
    app.call = types.MethodType(call, app)
    app.get_response = types.MethodType(get_response, app)
    return app

def get_response(self, msg):
    global new, interrupted
    thread_id = '1234'
    config = {"configurable": {"thread_id": thread_id}}

    if new:
        system_prompt = TODO_USAGE_INSTRUCTIONS + "\n\n" + MAIN_AGENT_SYSTEM_PROMPT
        initial_state = {
            "messages": [SystemMessage(content=system_prompt), HumanMessage(content=msg)]
            }
        response = self.invoke(initial_state, config=config)
        new = False
        if '__interrupt__' in response:
            interrupted = True
            return response['__interrupt__'][-1].value
        else:
            return response['messages'][-1].content
    else:
        if interrupted:
            response = self.invoke(Command(resume=msg), config=config)
            if '__interrupt__' in response:
                return response['__interrupt__'][-1].value
            else:
                interrupted = False
                return response['messages'][-1].content
        else:
            state = {
                "messages": [HumanMessage(content=msg)]
                }
            response = self.invoke(state, config=config)
            if '__interrupt__' in response:
                interrupted = True
                return response['__interrupt__'][-1].value
            else:
                interrupted = False
                return response['messages'][-1].content
            
def get_response_stream(self, msg):
    global new, interrupted
    thread_id = '1234'
    config = {"configurable": {"thread_id": thread_id}}

    if new:
        system_prompt = TODO_USAGE_INSTRUCTIONS + "\n\n" + MAIN_AGENT_SYSTEM_PROMPT
        initial_state = {
            "messages": [SystemMessage(content=system_prompt), HumanMessage(content=msg)]
            }
        response = self.stream(initial_state, config=config)
        new = False
        if '__interrupt__' in response:
            interrupted = True
            return response['__interrupt__'][-1].value
        else:
            return response['messages'][-1].content
    else:
        if interrupted:
            response = self.stream(Command(resume=msg), config=config)
            if '__interrupt__' in response:
                return response['__interrupt__'][-1].value
            else:
                interrupted = False
                return response['messages'][-1].content
        else:
            state = {
                "messages": [HumanMessage(content=msg)]
                }
            response = self.stream(state, config=config)
            if '__interrupt__' in response:
                interrupted = True
                return response['__interrupt__'][-1].value
            else:
                interrupted = False
                return response['messages'][-1].content
            
def compilar_agente():
    turbo_app = turbinar_app(app)
    return turbo_app
#endregion


#####################################################################################################################################